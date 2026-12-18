// Package aiagent is the import path of releases before the sdk module.
//
// Deprecated: Use github.com/Cloverhound/webex-cli/sdk/aiagent, whose module
// does not bring in the CLI's dependencies. Every name here is that package's.
package aiagent

import (
	"context"

	"github.com/Cloverhound/webex-cli/sdk/aiagent"
	"github.com/Cloverhound/webex-cli/sdk/webexapi"
)

type (
	Conversation = aiagent.Conversation
	Preview      = aiagent.Preview
	Turn         = aiagent.Turn
)

func BotToken(ctx context.Context, c *webexapi.Client, studio, orgUUID, agentID string) (string, error) {
	return aiagent.BotToken(ctx, c, studio, orgUUID, agentID)
}

func NewConversation(agentID string) (Conversation, error) { return aiagent.NewConversation(agentID) }
func PreviewHosts(studio string) (runtime, origin string, err error) {
	return aiagent.PreviewHosts(studio)
}
func RedactSecrets(body []byte) []byte { return aiagent.RedactSecrets(body) }
