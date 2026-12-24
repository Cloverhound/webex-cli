// Package webexops is the table of Webex API operations, generated from Cisco's
// Postman collections by codegen/generate_cli.py. Each operation is an exported
// *Operation, so a program that names one fails to build when a collection
// refresh drops or renames it. Call sends an operation through a webexapi.Client.
//
// Bodies and responses are JSON documents, not Go types: the collections' example
// bodies do not match what Webex returns, so generated structs would be wrong.
package webexops

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"slices"
	"sort"
	"strings"

	"github.com/Cloverhound/webex-cli/sdk/webexapi"
)

// Host names the API host an operation is served from.
type Host string

const (
	HostWebex            Host = "webex"
	HostIdentity         Host = "identity"
	HostAnalytics        Host = "analytics"
	HostAnalyticsCalling Host = "analytics-calling"
	HostCC               Host = "cc"
	HostAIAgent          Host = "ai-agent"
)

// URL returns the host's base URL.
func (h Host) URL(hosts webexapi.Hosts) string {
	switch h {
	case HostIdentity:
		return hosts.Identity
	case HostAnalytics:
		return hosts.Analytics
	case HostAnalyticsCalling:
		return hosts.AnalyticsCalling
	case HostCC:
		return hosts.CC
	case HostAIAgent:
		return hosts.AIAgent
	default:
		return hosts.Webex
	}
}

// In says where a parameter is sent.
type In string

const (
	InPath   In = "path"
	InQuery  In = "query"
	InHeader In = "header"

	// InAgentToken is AI Agent Studio's bot-access-token header, which selects
	// the agent of a v1 call. Its value is the agent's runtime token; see
	// aiagent.BotToken. The CLI looks it up from --agent-id.
	InAgentToken In = "agent-token"
)

// TimeRange says how the CLI's --last fills an operation's from and to
// parameters.
type TimeRange string

const (
	TimeISO     TimeRange = "iso"
	TimeEpochMs TimeRange = "epoch-ms"
)

// Param is one path, query or header parameter.
type Param struct {
	// Name is the parameter as the API names it.
	Name string
	In   In

	// Value is fixed; no flag gives it.
	Value string

	// Flag is the CLI flag that gives the value, in kebab case. Parameters that
	// share a flag share a value, and the first of them declares the flag with
	// its Usage and Required.
	Flag     string
	Usage    string
	Required bool

	// OrgUUID means the API takes the organization's UUID. Call converts a base64
	// organization ID to it.
	OrgUUID bool

	// Slashes means a path parameter's value is several path segments, such as
	// a storage path: each segment is escaped and the slashes are kept.
	Slashes bool
}

// Body says an operation sends a body.
type Body struct {
	// Fields are top-level body fields the CLI offers as flags. Bodies that are
	// not flat have none.
	Fields []BodyField

	// Example is the collection's example of a body that is not flat, as
	// indented JSON. Its values are Postman placeholders such as "<string>",
	// which give a field's type, or one sample value.
	Example string
}

// BodyField is one top-level body field.
type BodyField struct {
	// Name is the field as the API names it.
	Name string

	// Flag gives the field's value. A field that repeats a parameter's name uses
	// that parameter's flag.
	Flag string

	// Type is string, bool, int64, float64 or []string.
	Type string
}

// Upload says an operation's body is a multipart form. The collections describe
// these forms only in words, if at all, so each was measured against Webex.
type Upload struct {
	// Parts are the form's parts, in the order they are sent.
	Parts []Part
}

// PartKind says what a form part carries.
type PartKind string

const (
	// PartFile is a file's contents, sent with the file's name.
	PartFile PartKind = "file"

	// PartJSON is a JSON document. The CLI reads it from --body or --body-file.
	PartJSON PartKind = "json"

	// PartFileName is a name for the upload's file part. The CLI takes it from
	// that file's path unless the part's flag gives one.
	PartFileName PartKind = "file-name"

	// PartText is a plain value, such as an ID, which the part's flag gives.
	PartText PartKind = "text"
)

// Part is one part of an upload's form.
type Part struct {
	// Name is the part's form field name.
	Name string
	Kind PartKind

	// Flag is the CLI flag that gives a file's path, a file name or a text
	// value. A JSON part has none.
	Flag     string
	Usage    string
	Required bool

	// Example is a JSON part's value in the collection's example body, as
	// indented JSON with values like Body.Example's; empty when it gives none.
	Example string
}

// PutMode is what a PUT does to the fields its body leaves out.
type PutMode string

// PutKeepOmitted means a field the body leaves out keeps its value.
const PutKeepOmitted PutMode = "keep-omitted"

// Clear says how a field's value is removed.
type Clear string

const (
	// ClearEither means sending null or "" removes the value.
	ClearEither Clear = "either"

	// ClearNever means the value cannot be removed: Webex refuses null and "",
	// or answers success and keeps the value.
	ClearNever Clear = "never"

	// ClearNull means null removes the value and Webex refuses "".
	ClearNull Clear = "null"
)

// BodyFacts are facts about the fields of an operation's JSON body. A field is
// given by its path: names separated by /, with [] for each item of a list, as
// in overrides[]/type. The paths of a body that is itself a list start with
// []/.
type BodyFacts struct {
	// Required are the fields a write needs. A field inside an object or a
	// list item is needed when that object or item is sent.
	Required []string

	// RequiredEvidence is how each Required field that a live test confirmed
	// was found, by path; the others only Cisco's spec states.
	RequiredEvidence map[string]string

	// RequiredWhen are fields a write needs when another field has one of some
	// values.
	RequiredWhen []RequiredWhen

	Fields []FieldFacts
}

// RequiredWhen says the Required fields are needed when Field is one of In.
type RequiredWhen struct {
	Field    string   `json:"field"`
	In       []string `json:"in"`
	Required []string `json:"required"`

	// Evidence is how the rule was found: its probe script, or the change that
	// measured it.
	Evidence string `json:"evidence,omitempty"`
}

// Computed says how Webex sets a field's value, following Terraform's names.
type Computed string

const (
	// ComputedAlways means Webex sets the value and ignores what a write sends,
	// as Terraform's Computed. A write may send it back unchanged or not at all.
	ComputedAlways Computed = "always"

	// ComputedDefault means Webex fills the value when a write leaves the field
	// out, and keeps a value that is sent, as Terraform's Optional and Computed.
	ComputedDefault Computed = "default"
)

// Omitted is what a write does to a field its body leaves out.
type Omitted string

const (
	// OmittedClears means leaving the field out removes its value.
	OmittedClears Omitted = "clears"

	// OmittedKeeps means leaving the field out keeps its value.
	OmittedKeeps Omitted = "keeps"
)

// Ref says which objects a field's value names, by the list operation that
// returns them: the value is the ID of one of the list's items, or for a list
// of IDs, each ID is.
type Ref struct {
	// List is the operation that lists the objects, when one list holds them
	// all.
	List *Operation

	// By is the field, in the same object, whose value chooses the list when the
	// field names one of several kinds of object; Lists gives each value's list.
	By    string
	Lists map[string]*Operation
}

// FieldFacts are facts about one body field.
type FieldFacts struct {
	Path string

	// ReadOnly means reads return the field and a write must not send it.
	ReadOnly bool

	// WriteOnly means a write takes the field and reads never return it, such as
	// a password. Terraform calls it a write-only argument.
	WriteOnly bool

	// Computed is how Webex sets the value, when it does.
	Computed Computed

	// Ref is which objects the value names, when it is an ID.
	Ref *Ref

	// ReadAs is where reads give the value, when they give it under another
	// path: names separated by /, as in location/id.
	ReadAs string

	// Omitted is what an update does with the field when its body leaves it
	// out, when that has been tested.
	Omitted Omitted

	// Whole means an object sent in the field replaces the whole object: a
	// field it leaves out is removed.
	Whole bool

	// NotNull means a write must not send null: send the empty value, or leave
	// the field out.
	NotNull bool

	// Clear is how the value is removed, when that has been tested.
	Clear Clear

	// WriteEnum are the values a write accepts, when they are fewer than the
	// values reads return.
	WriteEnum []string

	// Pattern is a regular expression a string value must match.
	Pattern string

	// Immutable means an update must not change the value a create gave.
	Immutable bool

	// Evidence is how each fact that a live test confirmed was found, by its
	// rule; the facts without an entry only Cisco's spec states.
	Evidence map[Rule]string
}

// AnswerFacts are facts about the fields of an operation's JSON answer. A field's
// path is given as in BodyFacts.
type AnswerFacts struct {
	Fields []FieldFacts
}

// ListItems is what a list operation's items leave out.
type ListItems struct {
	// Partial is the item read that gives the whole object: the list's items
	// lack some of its fields.
	Partial *Operation

	// Evidence is how the fact was found: its probe script, or the change that
	// measured it.
	Evidence string
}

// Job is how to follow the job a POST starts. Polling, and how long to wait,
// are the caller's.
type Job struct {
	// Status reads the job's state, and Errors what went wrong in it. Each takes
	// the job's ID as its one path parameter.
	Status, Errors *Operation

	// ID is the field of the POST's answer that holds the job's ID, and State
	// the field of the Status answer to watch.
	ID, State string

	// Done and Failed are the final values of State.
	Done, Failed []string

	Evidence string
}

// NeedsFirst is an operation that must succeed first, and how the two name the
// same object.
type NeedsFirst struct {
	Op *Operation

	// Same maps where this operation names the object to where Op does: each side
	// is path:<name>, query:<name> or body:<path>, as in
	// {"path:locationId": "body:locationId"}.
	Same map[string]string

	// When says, in words, which objects need Op first, such as "the location
	// has Webex Calling"; the others don't.
	When string

	Evidence string
}

// Refused is where a successful answer lists the items Webex refused, such as
// dial patterns, while it applied the others. Each is a field path with names
// separated by /.
type Refused struct {
	// List is the answer's list of refused items. Name is the field of an item
	// that names it, and Message the one that says why it was refused.
	List    string `json:"list"`
	Name    string `json:"name"`
	Message string `json:"message"`

	Evidence string `json:"evidence,omitempty"`
}

// Group is a set of operations published under one CLI command.
type Group struct {
	Area, Name string
	Aliases    []string
	Summary    string
}

// Operation is one API call.
type Operation struct {
	// ID is the operation's Go variable name: its area, method and path, such as
	// CcGetOrganizationByOrgidV2Team. A route the collection lists more than once
	// with different requests is exported as one operation with every listing's
	// parameters; that operation is not a CLI command, and its listings are found
	// with Operations.
	ID string

	// Area, Group and Command are the CLI names: webex <area> <group> <command>.
	// Command is empty for an operation that is not a CLI command.
	Area, Group, Command string
	Aliases              []string

	// Summary and Description come from the Postman collection.
	Summary, Description string

	// Notes are API behaviour seen on live calls that the collection leaves out
	// or gets wrong, such as a field that another field needs. They come from
	// x-webex-notes in codegen/overlays.
	Notes string

	Method string
	Host   Host

	// Path is the path template, with each path parameter as {name}.
	Path string

	Params []Param

	// Body is the JSON body the collection gives the operation, nil when it gives
	// none. A body in Args is sent either way, such as a multipart upload the
	// collection describes only in words.
	Body *Body

	// Upload is the multipart form the operation sends, nil when it sends none.
	// Call sends the form that Args gives as its Body and ContentType.
	Upload *Upload

	// Paging is how the operation's list is read to its end; nil when it is not
	// a list, or its paging is unknown.
	Paging *webexapi.Paging

	TimeRange TimeRange

	// Accept, when set, replaces application/json as the accepted type.
	Accept string

	// ContentType, when set, replaces application/json as the type of the body,
	// unless Args gives one: a type tested live, else the one Cisco's spec
	// documents.
	ContentType string

	// OrgInBody means the write takes the organization only as orgId in its JSON
	// body; webexapi.Client.Send adds it from the request's Org.
	OrgInBody bool

	// OtherOrgs means the answer rightly names other organizations, so Send does
	// not check it against the organization the request names.
	OtherOrgs bool

	// OrgFields are where the answer names its organization, besides the orgId
	// fields Send always reads: field names separated by /, such as
	// fnMetadata/orgId, with [] for each item of a list, as in
	// Resources[]/meta/organizationId.
	OrgFields []string

	// Put is what the PUT does to fields its body leaves out, when it has been
	// tested: PutKeepOmitted.
	Put PutMode

	// BodyFacts are what Cisco's spec and codegen/overlays say about the body's
	// fields; nil when they say nothing. Nothing here acts on them: they tell a
	// caller how to build a body Webex accepts.
	BodyFacts *BodyFacts

	// AnswerFacts are the references in the fields of the JSON answer, by the
	// answer's paths; nil when there are none.
	AnswerFacts *AnswerFacts

	// ListItems says what the list's items leave out; nil when that has not been
	// tested.
	ListItems *ListItems

	// Job says how to follow the job a POST starts; nil when it starts none.
	Job *Job

	// NeedsFirst is an operation that must succeed on the same object before
	// this one is accepted; nil when there is none. Nothing here runs it.
	NeedsFirst *NeedsFirst

	// Refused says where a successful answer lists the items Webex refused,
	// having applied the others; nil when it lists none. webexapi.Client.Send
	// returns a *webexapi.RefusedError when that list is not empty.
	Refused *Refused

	// Redact means answers carry AI agent credentials, which
	// aiagent.RedactSecrets removes. Call and All return answers and errors as
	// Webex sends them; a caller that shows them removes the credentials.
	Redact bool

	// Private means the API is AI Agent Studio's, which Cisco does not document or
	// support.
	Private bool
}

// Args are an operation's values.
type Args struct {
	// Params are the parameter values by API name. Empty values are not sent.
	Params map[string]string

	// Query gives a query parameter's values when it is sent more than once, in
	// place of its value in Params.
	Query url.Values

	// Body is sent when it is not empty; ContentType defaults to
	// application/json.
	Body        []byte
	ContentType string

	// AllowEmptyPath sends a path parameter with no value as its {name}, as the
	// CLI does for an empty flag. Without it, a missing path value is an error.
	AllowEmptyPath bool

	// Org is the organization the call is for; see webexapi.Request's Org.
	Org string
}

// Request is the request that sends an operation with its arguments. Arguments
// the operation cannot send are an error: a name it has no parameter for, a value
// for a fixed parameter, or a missing path value.
func (op *Operation) Request(hosts webexapi.Hosts, args Args) (webexapi.Request, error) {
	l, err := op.List(hosts, args)
	if err != nil {
		return webexapi.Request{}, err
	}
	return webexapi.Request{
		Method: l.Method, URL: webexapi.WithQuery(l.URL, l.Query), Body: l.Body,
		ContentType: l.ContentType, Header: l.Header, Redact: l.Redact, Org: args.Org,
	}, nil
}

// List is the request that reads an operation's list with its arguments, before
// paging. Its arguments are checked as Request's are.
func (op *Operation) List(hosts webexapi.Hosts, args Args) (webexapi.List, error) {
	if err := op.check(args); err != nil {
		return webexapi.List{}, err
	}
	return op.list(hosts, args), nil
}

// check refuses arguments the operation cannot send as given.
func (op *Operation) check(args Args) error {
	params := map[string]Param{}
	for _, p := range op.Params {
		params[p.Name] = p
	}
	for name, v := range args.Params {
		p, ok := params[name]
		switch {
		case !ok:
			return fmt.Errorf("%s has no parameter %q", op.ID, name)
		case p.Value != "" && v != "":
			return fmt.Errorf("%s's parameter %q is fixed", op.ID, name)
		}
	}
	for name := range args.Query {
		if p, ok := params[name]; !ok || p.In != InQuery {
			return fmt.Errorf("%s has no query parameter %q", op.ID, name)
		}
	}
	var missing []string
	for _, p := range op.Params {
		if p.In == InPath && p.Value == "" && args.Params[p.Name] == "" && !args.AllowEmptyPath {
			missing = append(missing, p.Name)
		}
	}
	if len(missing) > 0 {
		return fmt.Errorf("%s needs the path parameter %s", op.ID, strings.Join(missing, ", "))
	}
	return nil
}

func (op *Operation) list(hosts webexapi.Hosts, args Args) webexapi.List {
	path := map[string]string{}
	segments := map[string]string{}
	query := url.Values{}
	header := http.Header{}
	if op.Accept != "" {
		header.Set("Accept", op.Accept)
	}
	for _, p := range op.Params {
		v := p.Value
		if v == "" {
			v = args.Params[p.Name]
		}
		if v == "" {
			continue
		}
		if p.OrgUUID {
			v = webexapi.DecodeOrgID(v)
		}
		switch {
		case p.In == InPath && p.Slashes:
			parts := strings.Split(v, "/")
			for i, part := range parts {
				parts[i] = url.PathEscape(part)
			}
			segments[p.Name] = strings.Join(parts, "/")
		case p.In == InPath:
			path[p.Name] = v
		case p.In == InQuery:
			query.Set(p.Name, v)
		case p.In == InHeader, p.In == InAgentToken:
			header.Set(p.Name, v)
		}
	}
	for k, vs := range args.Query {
		vs = slices.Clone(vs)
		if op.takesOrgUUID(k) {
			for i := range vs {
				vs[i] = webexapi.DecodeOrgID(vs[i])
			}
		}
		query[k] = vs
	}
	u := webexapi.FillPath(op.Host.URL(hosts)+op.Path, path)
	for name, v := range segments {
		u = strings.ReplaceAll(u, "{"+name+"}", v)
	}
	l := webexapi.List{
		Method: op.Method,
		URL:    u,
		Query:  query,
		Header: header,
		Name:   op.Path,
	}
	l.Body, l.ContentType = args.Body, args.ContentType
	if l.ContentType == "" {
		l.ContentType = op.ContentType
	}
	return l
}

// takesOrgUUID reports whether the query parameter name takes the org UUID.
func (op *Operation) takesOrgUUID(name string) bool {
	for _, p := range op.Params {
		if p.In == InQuery && p.Name == name && p.OrgUUID {
			return true
		}
	}
	return false
}

// Call sends an operation. Arguments it cannot send are an error, and nothing is
// sent; see Request.
func Call(ctx context.Context, c *webexapi.Client, hosts webexapi.Hosts, op *Operation, args Args) (*webexapi.Response, error) {
	r, err := op.Request(hosts, args)
	if err != nil {
		return nil, err
	}
	resp, err := c.Send(ctx, r)
	return resp, named(op, err)
}

// named gives a *webexapi.WrongOrgError or *webexapi.RefusedError the operation's
// ID.
func named(op *Operation, err error) error {
	var wrongOrg *webexapi.WrongOrgError
	if errors.As(err, &wrongOrg) {
		wrongOrg.Operation = op.ID
	}
	var refused *webexapi.RefusedError
	if errors.As(err, &refused) {
		refused.Operation = op.ID
	}
	return err
}

// All reads every page of an operation's list and returns its items, checked as
// Call's are.
func All(ctx context.Context, c *webexapi.Client, hosts webexapi.Hosts, op *Operation, args Args) ([]json.RawMessage, error) {
	if op.Paging == nil {
		return nil, fmt.Errorf("%s is not a list that can be read to its end", op.ID)
	}
	l, err := op.List(hosts, args)
	if err != nil {
		return nil, err
	}
	items, err := c.All(ctx, l, *op.Paging)
	return items, named(op, err)
}

type area struct {
	groups     []Group
	operations []*Operation
}

// Areas lists the areas, such as calling and cc.
func Areas() []string {
	names := make([]string, 0, len(areas))
	for name := range areas {
		names = append(names, name)
	}
	sort.Strings(names)
	return names
}

// Groups lists an area's groups, in collection order. The list is a copy.
func Groups(areaName string) []Group {
	groups := slices.Clone(areas[areaName].groups)
	for i := range groups {
		groups[i].Aliases = slices.Clone(groups[i].Aliases)
	}
	return groups
}

// Operations lists an area's operations as the CLI's commands, in collection
// order; operations that combine a route's listings are not in it. The list is a
// copy; the operations it points to are shared and must not be changed.
func Operations(areaName string) []*Operation { return slices.Clone(areas[areaName].operations) }
