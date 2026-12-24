package apicmd

import (
	"fmt"
	"strings"

	"github.com/Cloverhound/webex-cli/sdk/webexops"
)

// refuseUntrue is an error listing the facts a live test confirmed that the body
// breaks, so the CLI sends nothing; nil when it breaks none. Facts only Cisco's
// spec states are left out: many are wrong, and a request that works today must
// still be sent. A body that is not JSON is left to Webex to answer.
func refuseUntrue(op *webexops.Operation, body []byte) error {
	problems, err := op.Check(body, nil)
	if err != nil {
		return nil
	}
	var lines []string
	for _, p := range problems {
		if p.Tested() {
			lines = append(lines, "  - "+p.String())
		}
	}
	if len(lines) == 0 {
		return nil
	}
	return fmt.Errorf("not sent: the body breaks what Webex is known to do with this request:\n%s\n"+
		"Fix the body, or send it anyway with --skip-checks.", strings.Join(lines, "\n"))
}

// hasTestedFacts reports whether a live test confirmed any of the facts, so the
// command checks its body and offers --skip-checks.
func hasTestedFacts(f *webexops.BodyFacts) bool {
	if f == nil {
		return false
	}
	if len(f.RequiredEvidence) > 0 {
		return true
	}
	for _, w := range f.RequiredWhen {
		if w.Evidence != "" {
			return true
		}
	}
	for _, field := range f.Fields {
		for rule := range field.Evidence {
			if rule.Checked() {
				return true
			}
		}
	}
	return false
}
