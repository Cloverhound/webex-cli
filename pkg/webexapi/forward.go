// Package webexapi is the import path of releases before v0.19.0.
//
// Deprecated: Use github.com/Cloverhound/webex-cli/sdk/webexapi. Every name here
// is that package's.
package webexapi

import (
	"context"
	"net/url"
	"time"

	"github.com/Cloverhound/webex-cli/sdk/webexapi"
)

type (
	APIError         = webexapi.APIError
	Client           = webexapi.Client
	Hosts            = webexapi.Hosts
	List             = webexapi.List
	Multipart        = webexapi.Multipart
	MultipartPart    = webexapi.MultipartPart
	Paging           = webexapi.Paging
	PagingMode       = webexapi.PagingMode
	RateLimitError   = webexapi.RateLimitError
	RedirectError    = webexapi.RedirectError
	Request          = webexapi.Request
	Response         = webexapi.Response
	WrongOrgError    = webexapi.WrongOrgError
	WrongRegionError = webexapi.WrongRegionError
)

const (
	DefaultCCRegion = webexapi.DefaultCCRegion

	Single = webexapi.Single
	Link   = webexapi.Link
	Pages  = webexapi.Pages
	Offset = webexapi.Offset
)

var (
	Regions           = webexapi.Regions
	CCRegions         = webexapi.CCRegions
	ErrIncompleteList = webexapi.ErrIncompleteList
)

func AnalyticsCallingHost(region string) string { return webexapi.AnalyticsCallingHost(region) }
func DecodeOrgID(id string) string              { return webexapi.DecodeOrgID(id) }
func EncodeOrgID(id string) string              { return webexapi.EncodeOrgID(id) }
func FillPath(template string, params map[string]string) string {
	return webexapi.FillPath(template, params)
}
func RetryAfter(header string) time.Duration           { return webexapi.RetryAfter(header) }
func WithQuery(rawURL string, query url.Values) string { return webexapi.WithQuery(rawURL, query) }
func HostsFor(region, ccRegion string) (Hosts, error)  { return webexapi.HostsFor(region, ccRegion) }
func EncodeMultipart(parts []MultipartPart) (Multipart, error) {
	return webexapi.EncodeMultipart(parts)
}
func MultipartFile(fields map[string]string, fieldName, path string, limit int64) (Multipart, error) {
	return webexapi.MultipartFile(fields, fieldName, path, limit)
}
func FindCCRegion(ctx context.Context, c *Client, orgID string) (string, error) {
	return webexapi.FindCCRegion(ctx, c, orgID)
}
