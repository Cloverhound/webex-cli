package apicmd

import (
	"io"
	"net/http"
	"os"
	"strings"
	"testing"

	"github.com/Cloverhound/webex-cli/internal/config"
	"github.com/Cloverhound/webex-cli/sdk/webexops"
)

type answer struct {
	status int
	body   string
}

func (a answer) RoundTrip(r *http.Request) (*http.Response, error) {
	return &http.Response{StatusCode: a.status, Header: http.Header{"Content-Type": {"application/json"}},
		Body: io.NopCloser(strings.NewReader(a.body)), Request: r}, nil
}

// run runs a command for op against an answer, and returns what it printed and
// its error.
func run(t *testing.T, op *webexops.Operation, a answer) (string, error) {
	t.Helper()
	saved := http.DefaultTransport
	http.DefaultTransport = a
	t.Cleanup(func() { http.DefaultTransport = saved })
	config.SetToken("token")
	t.Cleanup(func() { config.SetToken("") })

	r, w, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	stdout := os.Stdout
	os.Stdout = w
	cmd := NewCommand(op)
	cmd.SetArgs(nil)
	cmd.SilenceUsage, cmd.SilenceErrors = true, true
	runErr := cmd.Execute()
	os.Stdout = stdout
	w.Close()
	out, _ := io.ReadAll(r)
	return string(out), runErr
}

func TestTheCLILeavesCredentialsOutOfWhatItPrints(t *testing.T) {
	op := &webexops.Operation{ID: "Test", Command: "get", Method: "GET", Host: webexops.HostWebex, Path: "/agents", Redact: true}
	out, err := run(t, op, answer{200, `{"id":"a","bot_access_token":"secret"}`})
	if err != nil || strings.Contains(out, "secret") || !strings.Contains(out, `"id"`) {
		t.Fatalf("printed %q, %v", out, err)
	}
	_, err = run(t, op, answer{400, `{"bot_access_token":"secret"}`})
	if err == nil || strings.Contains(err.Error(), "secret") {
		t.Fatalf("error %v", err)
	}
}

func TestTheCLIPrintsOtherAnswersAsTheyCame(t *testing.T) {
	op := &webexops.Operation{ID: "Test", Command: "get", Method: "GET", Host: webexops.HostWebex, Path: "/things"}
	out, err := run(t, op, answer{200, `{"bot_access_token":"kept"}`})
	if err != nil || !strings.Contains(out, "kept") {
		t.Fatalf("printed %q, %v", out, err)
	}
}
