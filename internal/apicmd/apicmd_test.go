package apicmd

import (
	"fmt"
	"strings"
	"testing"

	"github.com/Cloverhound/webex-cli/internal/aiagent"
	"github.com/Cloverhound/webex-cli/pkg/webexops"
)

func TestLongHelp(t *testing.T) {
	for _, tc := range []struct {
		name string
		op   webexops.Operation
		want string
	}{
		{"description only", webexops.Operation{Summary: "Get a user", Description: "Gets a user."},
			"Gets a user."},
		{"notes follow the description", webexops.Operation{Summary: "Get a user", Description: "Gets a user.", Notes: "Has no org."},
			"Gets a user.\n\nHas no org."},
		{"notes come before the example body", webexops.Operation{Summary: "Create a thing", Description: "Creates a thing.",
			Notes: "Send it whole.", Body: &webexops.Body{Example: "{}"}},
			"Creates a thing.\n\nSend it whole.\n\n" + bodyExampleHeading + "\n\n  {}"},
		{"caution comes last", webexops.Operation{Summary: "List agents", Description: "Lists agents.", Notes: "Paged.", Private: true},
			"Lists agents.\n\nPaged.\n\n" + aiagent.HelpCaution},
		{"summary leads when there is no description", webexops.Operation{Summary: "Get a user", Notes: "Has no org."},
			"Get a user\n\nHas no org."},
		{"nothing to add", webexops.Operation{Summary: "Get a user"}, ""},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if got := longHelp(&tc.op); got != tc.want {
				t.Errorf("longHelp() = %q, want %q", got, tc.want)
			}
		})
	}
}

func TestHelpShowsTheExampleOfABodyFlagsCannotGive(t *testing.T) {
	op := &webexops.Operation{
		Command: "create", Summary: "Create a thing", Description: "Create a thing in an organization.",
		Method: "POST", Path: "/things",
		Body: &webexops.Body{Example: "{\n  \"settings\": [\n    \"<string>\"\n  ]\n}"},
	}
	want := "Create a thing in an organization.\n\n" + bodyExampleHeading + "\n\n" +
		"  {\n    \"settings\": [\n      \"<string>\"\n    ]\n  }"
	if got := NewCommand(op).Long; got != want {
		t.Fatalf("help:\n%s\nwant:\n%s", got, want)
	}
}

func TestHelpWithoutADescriptionStartsWithTheSummary(t *testing.T) {
	op := &webexops.Operation{
		Command: "create", Summary: "Create a thing", Method: "POST", Path: "/things",
		Body: &webexops.Body{Example: "{}"},
	}
	want := "Create a thing\n\n" + bodyExampleHeading + "\n\n  {}"
	if got := NewCommand(op).Long; got != want {
		t.Fatalf("help:\n%s\nwant:\n%s", got, want)
	}
}

func TestHelpOfAPrivateOperationEndsWithItsNotice(t *testing.T) {
	op := &webexops.Operation{
		Command: "create", Method: "POST", Path: "/api/v1/things/", Private: true,
		Body: &webexops.Body{Example: "{}"},
	}
	long := NewCommand(op).Long
	if !strings.HasPrefix(long, bodyExampleHeading) || !strings.HasSuffix(long, aiagent.HelpCaution) {
		t.Fatalf("help:\n%s", long)
	}
}

func TestHelpShowsTheExampleOfAnUploadsJSONPart(t *testing.T) {
	op := &webexops.Operation{
		Command: "create", Summary: "Create a channel", Method: "POST", Path: "/channel",
		Upload: &webexops.Upload{Parts: []webexops.Part{
			{Name: "logoFileInfo", Kind: webexops.PartJSON, Example: "{\n  \"name\": \"<string>\"\n}"},
			{Name: "logoFile", Kind: webexops.PartFile, Flag: "logo-file"},
		}},
	}
	want := "Create a channel\n\n" + fmt.Sprintf(partExampleHeading, "logoFileInfo") + "\n\n" +
		"  {\n    \"name\": \"<string>\"\n  }"
	if got := NewCommand(op).Long; got != want {
		t.Fatalf("help:\n%s\nwant:\n%s", got, want)
	}
}

func TestHelpOfAFlatBodyIsItsDescription(t *testing.T) {
	op := &webexops.Operation{
		Command: "create", Description: "Create a thing.", Method: "POST", Path: "/things",
		Body: &webexops.Body{Fields: []webexops.BodyField{{Name: "name", Flag: "name", Type: "string"}}},
	}
	if got := NewCommand(op).Long; got != "Create a thing." {
		t.Fatalf("help: %q", got)
	}
}
