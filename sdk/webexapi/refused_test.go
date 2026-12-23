package webexapi

import (
	"context"
	"errors"
	"net/http"
	"strings"
	"testing"
)

const dialPatterns = "/v1/telephony/config/premisePstn/dialPlans/d/dialPatterns"

func TestAnAnswerListingRefusedItemsFails(t *testing.T) {
	srv, _ := statusServer(t, []int{http.StatusPartialContent}, `{"dialPatternStatus":[
		{"dialPattern":"+1abc","patternStatus":"INVALID","message":"[Error 27334] Invalid format. "},
		{"dialPattern":"+1555","patternStatus":"DUPLICATE","message":"taken"}]}`, nil)
	resp, err := (&Client{}).Send(context.Background(), Request{Method: "PUT", URL: srv.URL + dialPatterns, Body: []byte(`{}`)})
	var refused *RefusedError
	if !errors.As(err, &refused) {
		t.Fatalf("err %v, want a *RefusedError", err)
	}
	if resp == nil || resp.Status != http.StatusPartialContent {
		t.Errorf("response %v, want the 206 answer with the error", resp)
	}
	want := []Refusal{{"+1abc", "[Error 27334] Invalid format."}, {"+1555", "taken"}}
	if refused.Status != http.StatusPartialContent || len(refused.Refused) != 2 || refused.Refused[0] != want[0] || refused.Refused[1] != want[1] {
		t.Errorf("error %+v, want status 206 and %v", refused, want)
	}
	if msg := err.Error(); !strings.Contains(msg, "refused 2 of the items") || !strings.Contains(msg, "+1abc ([Error 27334] Invalid format.)") {
		t.Errorf("message %q does not name the refused items", msg)
	}
}

func TestAnAnswerWithoutRefusedItemsSucceeds(t *testing.T) {
	cases := map[string]struct {
		method, path, body string
	}{
		"an empty list":                {"PUT", dialPatterns, `{"dialPatternStatus":[]}`},
		"no list":                      {"PUT", dialPatterns, ``},
		"a body that is not JSON":      {"PUT", dialPatterns, `ok`},
		"another route with that list": {"POST", "/v1/telephony/config/premisePstn/actions/validateDialPatterns/invoke", `{"dialPatternStatus":[{"dialPattern":"x"}]}`},
	}
	for name, tc := range cases {
		t.Run(name, func(t *testing.T) {
			srv, _ := statusServer(t, []int{http.StatusOK}, tc.body, nil)
			if _, err := (&Client{}).Send(context.Background(), Request{Method: tc.method, URL: srv.URL + tc.path}); err != nil {
				t.Errorf("err %v, want none", err)
			}
		})
	}
}
