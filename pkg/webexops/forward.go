// Package webexops is the import path of releases before the sdk module.
//
// Deprecated: Use github.com/Cloverhound/webex-cli/sdk/webexops, whose module
// does not bring in the CLI's dependencies. Every name here is that package's,
// and each operation is the same *Operation.
package webexops

import (
	"context"
	"encoding/json"

	"github.com/Cloverhound/webex-cli/sdk/webexapi"
	"github.com/Cloverhound/webex-cli/sdk/webexops"
)

type (
	Args      = webexops.Args
	Body      = webexops.Body
	BodyField = webexops.BodyField
	Group     = webexops.Group
	Host      = webexops.Host
	In        = webexops.In
	Operation = webexops.Operation
	Param     = webexops.Param
	Part      = webexops.Part
	PartKind  = webexops.PartKind
	TimeRange = webexops.TimeRange
	Upload    = webexops.Upload
)

const (
	HostWebex            = webexops.HostWebex
	HostIdentity         = webexops.HostIdentity
	HostAnalytics        = webexops.HostAnalytics
	HostAnalyticsCalling = webexops.HostAnalyticsCalling
	HostCC               = webexops.HostCC
	HostAIAgent          = webexops.HostAIAgent

	InPath       = webexops.InPath
	InQuery      = webexops.InQuery
	InHeader     = webexops.InHeader
	InAgentToken = webexops.InAgentToken

	PartFile     = webexops.PartFile
	PartJSON     = webexops.PartJSON
	PartFileName = webexops.PartFileName
	PartText     = webexops.PartText

	TimeISO     = webexops.TimeISO
	TimeEpochMs = webexops.TimeEpochMs
)

func Call(ctx context.Context, c *webexapi.Client, hosts webexapi.Hosts, op *Operation, args Args) (*webexapi.Response, error) {
	return webexops.Call(ctx, c, hosts, op, args)
}

func All(ctx context.Context, c *webexapi.Client, hosts webexapi.Hosts, op *Operation, args Args) ([]json.RawMessage, error) {
	return webexops.All(ctx, c, hosts, op, args)
}

func Areas() []string                         { return webexops.Areas() }
func Groups(areaName string) []Group          { return webexops.Groups(areaName) }
func Operations(areaName string) []*Operation { return webexops.Operations(areaName) }
