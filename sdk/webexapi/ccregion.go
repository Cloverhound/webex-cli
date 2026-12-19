package webexapi

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"strings"
	"time"
)

// ccProbeTimeout bounds each data center's answer, so one that never answers does
// not keep the others from being asked.
var ccProbeTimeout = 10 * time.Second

// FindCCRegion finds the Contact Center data center from CCRegions that holds an
// organization, given as a UUID or base64 Webex ID. It reads the organization
// from each data center in turn, DefaultCCRegion first: the one that holds it
// answers, and the others answer 404. A data center gets 10 seconds to answer. An
// error says what each data center answered when none holds it.
func FindCCRegion(ctx context.Context, c *Client, orgID string) (string, error) {
	org := DecodeOrgID(strings.TrimSpace(orgID))
	if !isUUID(org) {
		return "", fmt.Errorf("finding the Contact Center data center: %q is not an organization ID", orgID)
	}
	var answers []string
	notFound := 0
	for _, region := range ccRegions {
		hosts, _ := HostsFor("", region)
		probe, cancel := context.WithTimeout(ctx, ccProbeTimeout)
		_, err := c.Send(probe, Request{Method: http.MethodGet, URL: hosts.CC + "/organization/" + url.PathEscape(org)})
		cancel()
		if err == nil {
			return region, nil
		}
		if ctx.Err() != nil {
			return "", ctx.Err()
		}
		var apiErr *APIError
		switch {
		case errors.As(err, &apiErr) && apiErr.Status == http.StatusNotFound:
			notFound++
		case errors.As(err, &apiErr):
			answers = append(answers, fmt.Sprintf("%s: %d", region, apiErr.Status))
		default:
			answers = append(answers, fmt.Sprintf("%s: %v", region, err))
		}
	}
	if notFound == len(ccRegions) {
		return "", fmt.Errorf("no Contact Center data center holds organization %s", org)
	}
	if notFound > 0 {
		answers = append(answers, fmt.Sprintf("404 from the other %d", notFound))
	}
	return "", fmt.Errorf("no Contact Center data center answered for organization %s (%s)", org, strings.Join(answers, ", "))
}
