package client

import (
	"bytes"
	"context"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"

	"github.com/Cloverhound/webex-cli/internal/config"
	"github.com/Cloverhound/webex-cli/sdk/webexapi"
)

func TestReadOnlyBlocksWritesBeforeSending(t *testing.T) {
	var hits int
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hits++
		w.Write([]byte(`{}`))
	}))
	defer srv.Close()
	defer config.SetReadOnly(false)

	config.SetReadOnly(true)

	blocked := []struct{ method, path string }{
		{"PUT", "/things/1"},
		{"PATCH", "/things/1"},
		{"DELETE", "/things/1"},
		{"POST", "/things"},
		{"POST", "/telephony/calls/retrieve"},
	}
	for _, b := range blocked {
		_, _, err := Do(NewRequest(srv.URL, b.method, b.path))
		if !errors.Is(err, ErrReadOnly) {
			t.Errorf("%s %s: got err %v, want ErrReadOnly", b.method, b.path, err)
		}
	}
	if hits != 0 {
		t.Fatalf("blocked requests reached the server %d times", hits)
	}

	if _, _, err := Do(NewRequest(srv.URL, "GET", "/things")); err != nil {
		t.Fatalf("GET: %v", err)
	}
	req := NewRequest(srv.URL, "POST", "/meetings/{meetingId}/registrants/query")
	req.PathParam("meetingId", "m1")
	if _, _, err := Do(req); err != nil {
		t.Fatalf("query POST: %v", err)
	}
	if hits != 2 {
		t.Fatalf("server hits = %d, want 2", hits)
	}

	config.SetReadOnly(false)
	if _, _, err := Do(NewRequest(srv.URL, "DELETE", "/things/1")); err != nil {
		t.Fatalf("DELETE outside read-only mode: %v", err)
	}
}

func TestDryRunShowsTheBodyAsSent(t *testing.T) {
	config.SetDryRun(true)
	defer config.SetDryRun(false)
	r, w, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	stderr := os.Stderr
	os.Stderr = w
	_, err = API("/people", "").Send(context.Background(), webexapi.Request{
		Method: "POST", URL: "https://webexapis.com/v1/people", Org: "6ab1d2c4-0000-4000-8000-00000000c1d0", Body: []byte(`{"emails":["a@example.com"]}`),
	})
	os.Stderr = stderr
	w.Close()
	out, _ := io.ReadAll(r)
	if !errors.Is(err, ErrDryRun) || !strings.Contains(string(out), `Body: {"orgId":"Y2lz`) {
		t.Fatalf("err %v, output:\n%s", err, out)
	}
}

func TestTheBodyIsReadOnlyToShowIt(t *testing.T) {
	reads := 0
	req, _ := http.NewRequest("POST", "https://example.com/x", strings.NewReader("{}"))
	req.GetBody = func() (io.ReadCloser, error) { reads++; return io.NopCloser(strings.NewReader("{}")), nil }
	if err := API("/x", "").BeforeSend(req); err != nil {
		t.Fatal(err)
	}
	if reads != 0 {
		t.Errorf("the body was read %d times with neither --debug nor --dry-run", reads)
	}
}

func TestAWrongRegionErrorNamesTheRegionToUse(t *testing.T) {
	cases := map[string]string{
		`{"message":"use https://analytics-calling-eu.webexapis.com"}`: "rerun with --region eu (or save it: webex config set region eu)",
		`{"message":"wrong region"}`:                                   "rerun with --region <us|ca|eu|eun|in|au>",
	}
	for body, want := range cases {
		srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.WriteHeader(http.StatusUnavailableForLegalReasons)
			w.Write([]byte(body))
		}))
		_, _, err := Do(NewRequest(srv.URL, "GET", "/cdr_feed"))
		srv.Close()
		if err == nil || !strings.Contains(err.Error(), want) {
			t.Errorf("%s: err = %v, want it to say %q", body, err, want)
		}
	}
}

// The secret straddles the point where the error message cuts the body, so a
// body cut before it is redacted would keep the secret's first part.
func TestRedactErrorsRemovesSecretsBeforeTheErrorRepeatsTheBody(t *testing.T) {
	secret := "SECRET-0123456789-0123456789"
	body := `{"error":"` + strings.Repeat("x", 480) + `","token":"` + secret + `"}`
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusBadRequest)
		w.Write([]byte(body))
	}))
	defer srv.Close()

	req := NewRequest(srv.URL, "GET", "/things")
	req.RedactErrors(func(b []byte) []byte { return bytes.ReplaceAll(b, []byte(secret), []byte("<redacted>")) })
	_, _, err := req.Do()
	if err == nil || strings.Contains(err.Error(), "SECRET") {
		t.Fatalf("err = %v, want an API error without the secret", err)
	}
	if !strings.Contains(err.Error(), "API error 400") {
		t.Fatalf("err = %v, want the status", err)
	}
}
