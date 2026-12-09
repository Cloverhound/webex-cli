package apicmd

import (
	"testing"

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
		{"caution comes last", webexops.Operation{Summary: "List agents", Description: "Lists agents.", Notes: "Paged.", Private: true},
			"Lists agents.\n\nPaged.\n\n" + privateAPINote},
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
