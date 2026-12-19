package webexapi

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"net/url"
	"strings"
)

// WrongOrgError is a read whose answer is for another organization than the one
// its URL names: Webex did not apply that organization to the request. The
// Response is returned with it.
type WrongOrgError struct {
	// Operation names the call: its method and path, or the operation's ID when
	// it was sent from the operation table.
	Operation string

	// Requested is the organization the URL names, and Answered the one the
	// answer names, each as given.
	Requested, Answered string
}

func (e *WrongOrgError) Error() string {
	return fmt.Sprintf("%s answered for organization %s, not %s, which the request named: "+
		"Webex did not apply the organization to this request, so its answer is not that organization's. "+
		"Sign in as an administrator of %s to read it", e.Operation, e.Answered, e.Requested, e.Requested)
}

// orgKeys are the fields that name the organization of an object Webex returns.
var orgKeys = []string{"orgId", "organizationId", "orgid"}

// route is a method and the segments of a path as served, without a leading v1,
// where * stands for one segment. The tables of routes are generated from
// codegen/overlays into zz_facts.go.
type route struct {
	method   string
	segments []string
}

// orgFieldRoute is a read whose answer names its organization in fields, given as
// paths of field names separated by /, such as fnMetadata/orgId, with [] for each
// item of a list. Names are separated by / because SCIM's contain dots.
type orgFieldRoute struct {
	route
	fields []string
}

func (r route) matches(method string, segments []string) bool {
	if r.method != method || len(segments) != len(r.segments) {
		return false
	}
	for i, s := range r.segments {
		if s != "*" && s != segments[i] {
			return false
		}
	}
	return true
}

func matchesAny(routes []route, method string, segments []string) bool {
	for _, r := range routes {
		if r.matches(method, segments) {
			return true
		}
	}
	return false
}

// requestedOrg is the organization a URL names: its orgId or organizationId query
// parameter, the path segment after organization, organizations, scim or
// flow-store, or a first path segment that is a UUID, as in Contact Center's flow
// and function routes.
func requestedOrg(u *url.URL) string {
	q := u.Query()
	for _, name := range []string{"orgId", "organizationId"} {
		if v := q.Get(name); v != "" {
			return v
		}
	}
	segments := pathSegments(u)
	if len(segments) > 0 && isUUID(segments[0]) {
		return segments[0]
	}
	for i := 0; i+1 < len(segments); i++ {
		switch segments[i] {
		case "organization", "organizations", "scim", "flow-store":
			return segments[i+1]
		}
	}
	return ""
}

// pathSegments are a URL's path segments, unescaped, without the Webex host's
// leading v1.
func pathSegments(u *url.URL) []string {
	segments := strings.Split(strings.Trim(u.Path, "/"), "/")
	if len(segments) > 0 && segments[0] == "v1" {
		segments = segments[1:]
	}
	return segments
}

// sameOrg compares organization IDs in either form. An ID that is not an
// organization's, in either form, cannot be compared and counts as the same.
func sameOrg(a, b string) bool {
	a, b = strings.ToLower(DecodeOrgID(a)), strings.ToLower(DecodeOrgID(b))
	if !isUUID(a) || !isUUID(b) {
		return true
	}
	return a == b
}

// fieldValues are the strings at a field path in a JSON value, such as
// fnMetadata/orgId or Resources[]/meta/organizationId.
func fieldValues(v any, path string) []string {
	if path == "" {
		if s, ok := v.(string); ok && s != "" {
			return []string{s}
		}
		return nil
	}
	name, rest, _ := strings.Cut(path, "/")
	fields, _ := v.(map[string]any)
	if list, ok := strings.CutSuffix(name, "[]"); ok {
		items, _ := fields[list].([]any)
		var out []string
		for _, item := range items {
			out = append(out, fieldValues(item, rest)...)
		}
		return out
	}
	return fieldValues(fields[name], rest)
}

// checkOrg returns a *WrongOrgError when a read's answer names another
// organization than the one its URL names. It looks at the answer's own org
// fields, those of its meta object, and those of each object in its top-level
// arrays, or in the answer itself when it is an array, and at the fields
// orgFieldRoutes give the route.
func checkOrg(method string, u *url.URL, body []byte) error {
	if method == "" {
		// net/http sends a request with no method as a GET.
		method = http.MethodGet
	}
	if method != http.MethodGet {
		return nil
	}
	requested := requestedOrg(u)
	if requested == "" {
		return nil
	}
	segments := pathSegments(u)
	if matchesAny(otherOrgRoutes, method, segments) {
		return nil
	}
	var answer any
	if json.Unmarshal(body, &answer) != nil {
		return nil
	}
	for _, r := range orgFieldRoutes {
		if !r.matches(method, segments) {
			continue
		}
		for _, field := range r.fields {
			for _, answered := range fieldValues(answer, field) {
				if !sameOrg(requested, answered) {
					return &WrongOrgError{Operation: method + " " + u.Path, Requested: requested, Answered: answered}
				}
			}
		}
	}
	var objects []any
	switch answer := answer.(type) {
	case []any:
		objects = answer
	case map[string]any:
		objects = append(objects, answer, answer["meta"])
		for _, v := range answer {
			if list, ok := v.([]any); ok {
				objects = append(objects, list...)
			}
		}
	}
	for _, o := range objects {
		fields, _ := o.(map[string]any)
		for _, key := range orgKeys {
			answered, _ := fields[key].(string)
			if answered != "" && !sameOrg(requested, answered) {
				return &WrongOrgError{Operation: method + " " + u.Path, Requested: requested, Answered: answered}
			}
		}
	}
	return nil
}

// withOrgInBody adds orgId to the JSON object body of a route that takes the
// organization only there, unless the body names one. org is the request's Org,
// else the organization its URL names; a body that is not a JSON object is sent
// as it is.
func withOrgInBody(method string, u *url.URL, org string, body []byte) []byte {
	if org == "" {
		org = requestedOrg(u)
	}
	if org == "" || !matchesAny(orgInBodyRoutes, method, pathSegments(u)) {
		return body
	}
	var fields map[string]json.RawMessage
	if json.Unmarshal(body, &fields) != nil || fields == nil {
		return body
	}
	if _, ok := fields["orgId"]; ok {
		return body
	}
	value, _ := json.Marshal(EncodeOrgID(DecodeOrgID(org)))
	// The field goes first and the rest of the body is kept byte for byte.
	rest := bytes.TrimSpace(body)[1:]
	out := append([]byte(`{"orgId":`), value...)
	if len(bytes.TrimSpace(rest)) > 1 {
		out = append(out, ',')
	}
	return append(out, rest...)
}
