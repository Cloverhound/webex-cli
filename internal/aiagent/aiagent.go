// Package aiagent supports the Contact Center commands for Webex AI Agent
// Studio, whose private API is described in codegen/supplemental.
package aiagent

import (
	"context"
	"errors"
	"fmt"
	"strings"

	"github.com/Cloverhound/webex-cli/internal/client"
	"github.com/Cloverhound/webex-cli/internal/config"
	"github.com/Cloverhound/webex-cli/sdk/aiagent"
	"github.com/Cloverhound/webex-cli/sdk/webexapi"
)

// studioURL is read at call time, after the command has chosen the org's data
// center, and is a variable so tests can point it at a fake Studio.
var studioURL = func() string { return config.AiAgentBaseURL }

// BotToken returns the runtime token of an AI agent in the current
// organization. Studio's v1 API selects the agent of a call by this token, and
// the v2 agent list is the only place a regular Webex login can read it.
func BotToken(agentID string) (string, error) {
	orgID := config.OrgID()
	if orgID == "" {
		return "", fmt.Errorf("no organization: log in or pass --organization")
	}
	token, err := aiagent.BotToken(context.Background(), client.API("/api/v2/organizations/{orgid}/agents/", ""), studioURL(), orgID, agentID)
	return token, client.CLIError(RedactError(err))
}

// RedactSecrets replaces Studio credentials in a JSON response; see
// aiagent.RedactSecrets.
func RedactSecrets(body []byte) []byte { return aiagent.RedactSecrets(body) }

// RedactError removes Studio credentials from the body of an API error and from
// the message of any error that wraps it; the SDK returns errors as Webex sends
// them.
func RedactError(err error) error {
	var apiErr *webexapi.APIError
	if !errors.As(err, &apiErr) {
		return err
	}
	before := apiErr.Error()
	apiErr.Body = aiagent.RedactSecrets(apiErr.Body)
	// A wrapping error's message was formatted when it was made.
	return &redacted{msg: strings.Replace(err.Error(), before, apiErr.Error(), 1), err: err}
}

type redacted struct {
	msg string
	err error
}

func (e *redacted) Error() string { return e.msg }
func (e *redacted) Unwrap() error { return e.err }
