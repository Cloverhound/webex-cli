package webexapi

import (
	"context"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

const (
	orgA = "11111111-1111-4111-8111-111111111111"
	orgB = "22222222-2222-4222-8222-222222222222"
)

// answerServer answers every request with body and keeps each request's body.
func answerServer(t *testing.T, body string) (*httptest.Server, *[]string) {
	t.Helper()
	var bodies []string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		data, _ := io.ReadAll(r.Body)
		bodies = append(bodies, string(data))
		w.Write([]byte(body))
	}))
	t.Cleanup(srv.Close)
	return srv, &bodies
}

func TestAReadAnsweredForAnotherOrgFails(t *testing.T) {
	cases := map[string]struct{ path, body string }{
		"a Webex list item":            {"/v1/people?orgId=" + EncodeOrgID(orgA), `{"items":[{"id":"p","orgId":"` + EncodeOrgID(orgB) + `"}]}`},
		"a Webex object":               {"/v1/workspaces/w?orgId=" + orgA, `{"id":"w","orgId":"` + EncodeOrgID(orgB) + `"}`},
		"a Contact Center list's meta": {"/organization/" + orgA + "/v2/team", `{"meta":{"orgid":"` + orgB + `"},"data":[]}`},
		"a Contact Center item":        {"/organization/" + orgA + "/team/t", `{"id":"t","organizationId":"` + orgB + `"}`},
		"a bare array's item":          {"/organization/" + orgA + "/v1/team", `[{"id":"t","organizationId":"` + orgB + `"}]`},
		"an item named by SCIM's path": {"/identity/scim/" + orgA + "/v2/Users", `{"Resources":[{"orgId":"` + orgB + `"}]}`},
		"a flow under the org's path":  {"/" + orgA + "/project/p/flows", `{"data":[{"orgId":"` + orgB + `"}]}`},
		"a flow in the flow store":     {"/flow-store/" + orgA + "/project/p/flows/f:export", `{"orgId":"` + orgB + `"}`},
		"a function under /v1":         {"/v1/" + orgA + "/functions", `[{"orgId":"` + orgB + `"}]`},
	}
	for name, tc := range cases {
		t.Run(name, func(t *testing.T) {
			srv, _ := answerServer(t, tc.body)
			resp, err := (&Client{}).Send(context.Background(), Request{Method: "GET", URL: srv.URL + tc.path})
			var wrongOrg *WrongOrgError
			if !errors.As(err, &wrongOrg) {
				t.Fatalf("err %v, want a *WrongOrgError", err)
			}
			if !sameOrg(wrongOrg.Requested, orgA) || !sameOrg(wrongOrg.Answered, orgB) || resp == nil {
				t.Errorf("error %+v, response %v", wrongOrg, resp)
			}
			if !strings.Contains(err.Error(), "Sign in as an administrator of") {
				t.Errorf("message %q does not say what to do", err)
			}
		})
	}
}

func TestAReadIsNotFailedWhenNothingNamesAnotherOrg(t *testing.T) {
	cases := map[string]struct{ method, path, body string }{
		"the same org in the other form": {"GET", "/v1/people?orgId=" + orgA, `{"items":[{"orgId":"` + EncodeOrgID(orgA) + `"}]}`},
		"a URL that names no org":        {"GET", "/v1/people/me", `{"orgId":"` + EncodeOrgID(orgB) + `"}`},
		"a partner route":                {"GET", "/v1/partner/tags/organizations?orgId=" + orgA, `[{"orgId":"` + orgB + `"}]`},
		"the organizations list":         {"GET", "/v1/organizations?orgId=" + orgA, `{"items":[{"orgId":"` + orgB + `"}]}`},
		"meeting participants":           {"GET", "/v1/meetingParticipants?orgId=" + orgA, `{"items":[{"orgId":"` + orgB + `"}]}`},
		"a write":                        {"POST", "/v1/people?orgId=" + orgA, `{"orgId":"` + orgB + `"}`},
		"a value that is not an org ID":  {"GET", "/organization/" + orgA + "/team/t", `{"organizationId":"1"}`},
		"a nested reference":             {"GET", "/organization/" + orgA + "/skill/s", `{"enum":{"organizationId":"` + orgB + `"}}`},
		"an answer that is not JSON":     {"GET", "/v1/people?orgId=" + orgA, `orgId`},
	}
	for name, tc := range cases {
		t.Run(name, func(t *testing.T) {
			srv, _ := answerServer(t, tc.body)
			if _, err := (&Client{}).Send(context.Background(), Request{Method: tc.method, URL: srv.URL + tc.path, Body: []byte(`{}`)}); err != nil {
				t.Fatal(err)
			}
		})
	}
}

func TestARequestWithNoMethodIsCheckedAsTheGETItIs(t *testing.T) {
	srv, _ := answerServer(t, `{"orgId":"`+orgB+`"}`)
	_, err := (&Client{}).Send(context.Background(), Request{URL: srv.URL + "/v1/people/p?orgId=" + orgA})
	var wrongOrg *WrongOrgError
	if !errors.As(err, &wrongOrg) {
		t.Fatalf("err %v, want a *WrongOrgError", err)
	}
}

func TestEveryPageOfAListIsChecked(t *testing.T) {
	page := 0
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		page++
		org := orgA
		if page == 2 {
			org = orgB
		}
		w.Write([]byte(`{"meta":{"orgid":"` + org + `","totalPages":2},"data":[{"id":"x"}]}`))
	}))
	t.Cleanup(srv.Close)
	l := List{Method: "GET", URL: srv.URL + "/organization/" + orgA + "/v2/team"}
	_, err := (&Client{}).All(context.Background(), l, Paging{Mode: Pages, Page: "page", Items: "data", TotalPages: "meta.totalPages"})
	var wrongOrg *WrongOrgError
	if !errors.As(err, &wrongOrg) || page != 2 {
		t.Fatalf("err %v after %d pages, want a *WrongOrgError on page 2", err, page)
	}
}

func TestTheOrgFieldsOfARouteAreChecked(t *testing.T) {
	saved := orgFieldRoutes
	t.Cleanup(func() { orgFieldRoutes = saved })
	const ext = "urn:scim:schemas:extension:cisco:webexidentity:2.0:User"
	orgFieldRoutes = []orgFieldRoute{{route{"GET", []string{"identity", "scim", "*", "v2", "Users"}},
		[]string{ext + "/meta/organizationId", "Resources[]/" + ext + "/meta/organizationId"}}}
	user := func(org string) string { return `{"` + ext + `":{"meta":{"organizationId":"` + org + `"}}}` }
	cases := map[string]struct {
		path, body string
		wrong      bool
	}{
		"an object's field":       {"/identity/scim/" + orgA + "/v2/Users", user(orgB), true},
		"a list item's field":     {"/identity/scim/" + orgA + "/v2/Users", `{"Resources":[` + user(orgA) + `,` + user(orgB) + `]}`, true},
		"the same org":            {"/identity/scim/" + orgA + "/v2/Users", `{"Resources":[` + user(orgA) + `]}`, false},
		"another route's answer":  {"/identity/scim/" + orgA + "/v2/Groups", user(orgB), false},
		"a field that is missing": {"/identity/scim/" + orgA + "/v2/Users", `{"Resources":[{"id":"u"}]}`, false},
	}
	for name, tc := range cases {
		t.Run(name, func(t *testing.T) {
			srv, _ := answerServer(t, tc.body)
			_, err := (&Client{}).Send(context.Background(), Request{Method: "GET", URL: srv.URL + tc.path})
			var wrongOrg *WrongOrgError
			if errors.As(err, &wrongOrg) != tc.wrong {
				t.Fatalf("err %v, want a *WrongOrgError: %v", err, tc.wrong)
			}
		})
	}
}

func TestOrgIsAddedToTheBodyOfRoutesThatTakeItOnlyThere(t *testing.T) {
	wantOrg := `{"orgId":"` + EncodeOrgID(orgA) + `"`
	cases := map[string]struct {
		method, path, org, body, want string
	}{
		"from Org":                              {"POST", "/v1/people", orgA, `{"emails":["a@example.com"]}`, wantOrg + `,"emails":["a@example.com"]}`},
		"from the URL's orgId":                  {"POST", "/v1/workspaces?orgId=" + orgA, "", ` {"displayName":"w"} `, wantOrg + `,"displayName":"w"}`},
		"into an empty object":                  {"PATCH", "/v1/licenses/users", EncodeOrgID(orgA), `{}`, wantOrg + `}`},
		"not over the caller's orgId":           {"POST", "/v1/people", orgA, `{"orgId":"mine"}`, `{"orgId":"mine"}`},
		"not into another route":                {"POST", "/v1/locations", orgA, `{"name":"l"}`, `{"name":"l"}`},
		"not for another method":                {"PUT", "/v1/workspaces", orgA, `{"name":"l"}`, `{"name":"l"}`},
		"not without an org":                    {"POST", "/v1/people", "", `{"emails":[]}`, `{"emails":[]}`},
		"not into a body that is not an object": {"POST", "/v1/people", orgA, `[1]`, `[1]`},
	}
	for name, tc := range cases {
		t.Run(name, func(t *testing.T) {
			srv, bodies := answerServer(t, `{}`)
			_, err := (&Client{}).Send(context.Background(), Request{Method: tc.method, URL: srv.URL + tc.path, Org: tc.org, Body: []byte(tc.body)})
			if err != nil {
				t.Fatal(err)
			}
			if got := (*bodies)[0]; got != tc.want {
				t.Errorf("sent %s\nwant %s", got, tc.want)
			}
		})
	}
}

// The bodies are those Webex sent in December 2026, trimmed.
func TestMaybeGone(t *testing.T) {
	cases := []struct {
		status int
		body   string
		want   bool
	}{
		{404, `{"message":"No workspace found for id: Y2lz","errors":[{"description":"No workspace found for id: Y2lz"}]}`, true},
		{404, `{"errorCode":4003,"message":"Hunt Group not found."}`, true},
		{404, `{"trackingId":"ccconfig_x","error":{"key":"404","reason":"Not Found"}}`, true},
		{404, `{"errorCode":400700,"message":"User Y2lz does not exist"}`, true},
		{404, `{"message":"No static resource hydra/v1/telephony/config/people/Y2lz/numbers for request"}`, false},
		{403, "<!doctype html><html lang=\"en\"><head><title>HTTP Status 403 – Forbidden</title>", true},
		{403, `{"error":{"key":"403","reason":"user profile of logged in user does not allow access to resource (cc_user) with id: [x]"}}`, true},
		{403, `{"error":{"key":"403","reason":"Access denied - Client is forbidden access to the resource"}}`, false},
		{400, `{"message":"Y2lz is not a valid ID."}`, true},
		{400, `{"errorCode":400,"message":"LicenseId format is incorrect."}`, false},
		{400, `{"error":{"key":"400","reason":"[siteId: should not be null or blank.]"}}`, false},
		{409, `{"message":"not found"}`, false},
	}
	for _, tc := range cases {
		if got := (&APIError{Status: tc.status, Body: []byte(tc.body)}).MaybeGone(); got != tc.want {
			t.Errorf("%d %s: MaybeGone = %v, want %v", tc.status, tc.body, got, tc.want)
		}
	}
}

func TestWrongRegionErrorNamesTheRegionOfItsEndpoint(t *testing.T) {
	cases := map[string]string{
		"https://analytics-calling-eu.webexapis.com": "eu",
		"https://analytics-calling.webexapis.com":    "us",
		"https://analytics-calling-au.webexapis.com": "au",
		"https://example.com":                        "",
		"":                                           "",
	}
	for endpoint, want := range cases {
		if got := (&WrongRegionError{Endpoint: endpoint}).Region(); got != want {
			t.Errorf("Region() of %q = %q, want %q", endpoint, got, want)
		}
	}
}

// dataCenters answers Contact Center reads by host: the status each data center
// gives, 404 for any other. A status of 0 never answers.
type dataCenters map[string]int

func (d dataCenters) RoundTrip(r *http.Request) (*http.Response, error) {
	status, ok := d[r.URL.Host]
	if ok && status == 0 {
		<-r.Context().Done()
		return nil, r.Context().Err()
	}
	if !ok {
		status = 404
	}
	return &http.Response{StatusCode: status, Body: io.NopCloser(strings.NewReader(`{"id":"x"}`)), Header: http.Header{}, Request: r}, nil
}

func TestFindCCRegion(t *testing.T) {
	cases := map[string]struct {
		answers dataCenters
		want    string
		wantErr string
	}{
		"the data center that answers": {dataCenters{"api.wxcc-eu2.cisco.com": 200}, "eu2", ""},
		"none holds the org":           {dataCenters{}, "", "no Contact Center data center holds organization " + orgA},
		"refused everywhere": {
			dataCenters{"api.wxcc-us1.cisco.com": 403, "api.wxcc-eu1.cisco.com": 403},
			"", "us1: 403, eu1: 403, 404 from the other 6",
		},
	}
	for name, tc := range cases {
		t.Run(name, func(t *testing.T) {
			c := &Client{HTTP: &http.Client{Transport: tc.answers}}
			got, err := FindCCRegion(context.Background(), c, EncodeOrgID(orgA))
			if got != tc.want || (tc.wantErr == "") != (err == nil) || (err != nil && !strings.Contains(err.Error(), tc.wantErr)) {
				t.Fatalf("got %q, %v; want %q, %q", got, err, tc.want, tc.wantErr)
			}
		})
	}
	if _, err := FindCCRegion(context.Background(), &Client{}, "person"); err == nil {
		t.Error("an ID that is not an org's was accepted")
	}
}

func TestADataCenterThatNeverAnswersDoesNotStopTheSearch(t *testing.T) {
	timeout := ccProbeTimeout
	ccProbeTimeout = 50 * time.Millisecond
	t.Cleanup(func() { ccProbeTimeout = timeout })
	c := &Client{HTTP: &http.Client{Transport: dataCenters{"api.wxcc-us1.cisco.com": 0, "api.wxcc-eu1.cisco.com": 200}}}
	got, err := FindCCRegion(context.Background(), c, orgA)
	if got != "eu1" || err != nil {
		t.Fatalf("got %q, %v; want eu1", got, err)
	}
}
