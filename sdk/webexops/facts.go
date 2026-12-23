package webexops

import "encoding/json"

// factsVersion is the version of facts.json's layout. Adding a key keeps it;
// renaming or removing one, or changing what one means, is a new version.
const factsVersion = 1

// factsFile is facts.json: the facts of every exported operation, keyed by its Go
// name, for programs in other languages. An operation that names another names it
// by its Go name.
type factsFile struct {
	Version    int                       `json:"version"`
	Operations map[string]operationFacts `json:"operations"`
}

type operationFacts struct {
	Method      string           `json:"method"`
	Host        Host             `json:"host"`
	Path        string           `json:"path"`
	Notes       string           `json:"notes,omitempty"`
	Accept      string           `json:"accept,omitempty"`
	ContentType string           `json:"contentType,omitempty"`
	OrgInBody   bool             `json:"orgInBody,omitempty"`
	OtherOrgs   bool             `json:"otherOrgs,omitempty"`
	OrgFields   []string         `json:"orgFields,omitempty"`
	Put         PutMode          `json:"put,omitempty"`
	BodyFacts   *bodyFactsJSON   `json:"bodyFacts,omitempty"`
	AnswerFacts *answerFactsJSON `json:"answerFacts,omitempty"`
	ListItems   *listItemsJSON   `json:"listItems,omitempty"`
	Job         *jobJSON         `json:"job,omitempty"`
	NeedsFirst  *needsFirstJSON  `json:"needsFirst,omitempty"`
	Refused     *Refused         `json:"refused,omitempty"`
}

type bodyFactsJSON struct {
	Required         []string          `json:"required,omitempty"`
	RequiredEvidence map[string]string `json:"requiredEvidence,omitempty"`
	RequiredWhen     []RequiredWhen    `json:"requiredWhen,omitempty"`
	Fields           []fieldFactsJSON  `json:"fields,omitempty"`
}

type answerFactsJSON struct {
	Fields []fieldFactsJSON `json:"fields"`
}

type fieldFactsJSON struct {
	Path      string          `json:"path"`
	ReadOnly  bool            `json:"readOnly,omitempty"`
	WriteOnly bool            `json:"writeOnly,omitempty"`
	Computed  Computed        `json:"computed,omitempty"`
	Ref       *refJSON        `json:"ref,omitempty"`
	ReadAs    string          `json:"readAs,omitempty"`
	NotNull   bool            `json:"notNull,omitempty"`
	Clear     Clear           `json:"clear,omitempty"`
	WriteEnum []string        `json:"writeEnum,omitempty"`
	Pattern   string          `json:"pattern,omitempty"`
	Immutable bool            `json:"immutable,omitempty"`
	Omitted   Omitted         `json:"omitted,omitempty"`
	Whole     bool            `json:"whole,omitempty"`
	Evidence  map[Rule]string `json:"evidence,omitempty"`
}

type refJSON struct {
	List  string            `json:"list,omitempty"`
	By    string            `json:"by,omitempty"`
	Lists map[string]string `json:"lists,omitempty"`
}

type listItemsJSON struct {
	Partial  string `json:"partial"`
	Evidence string `json:"evidence,omitempty"`
}

type jobJSON struct {
	Status   string   `json:"status"`
	Errors   string   `json:"errors,omitempty"`
	ID       string   `json:"id"`
	State    string   `json:"state"`
	Done     []string `json:"done"`
	Failed   []string `json:"failed,omitempty"`
	Evidence string   `json:"evidence,omitempty"`
}

type needsFirstJSON struct {
	Op       string            `json:"op"`
	Same     map[string]string `json:"same"`
	When     string            `json:"when,omitempty"`
	Evidence string            `json:"evidence,omitempty"`
}

// factsJSON is facts.json's content.
func factsJSON() ([]byte, error) {
	file := factsFile{Version: factsVersion, Operations: map[string]operationFacts{}}
	for _, op := range exported {
		file.Operations[op.ID] = factsOf(op)
	}
	data, err := json.MarshalIndent(file, "", " ")
	if err != nil {
		return nil, err
	}
	return append(data, '\n'), nil
}

func factsOf(op *Operation) operationFacts {
	f := operationFacts{
		Method: op.Method, Host: op.Host, Path: op.Path, Notes: op.Notes, Accept: op.Accept, ContentType: op.ContentType,
		OrgInBody: op.OrgInBody, OtherOrgs: op.OtherOrgs, OrgFields: op.OrgFields, Put: op.Put, Refused: op.Refused,
	}
	if b := op.BodyFacts; b != nil {
		f.BodyFacts = &bodyFactsJSON{Required: b.Required, RequiredEvidence: b.RequiredEvidence, RequiredWhen: b.RequiredWhen,
			Fields: fieldsJSON(b.Fields)}
	}
	if a := op.AnswerFacts; a != nil {
		f.AnswerFacts = &answerFactsJSON{Fields: fieldsJSON(a.Fields)}
	}
	if l := op.ListItems; l != nil {
		f.ListItems = &listItemsJSON{Partial: l.Partial.ID, Evidence: l.Evidence}
	}
	if j := op.Job; j != nil {
		f.Job = &jobJSON{Status: j.Status.ID, ID: j.ID, State: j.State, Done: j.Done, Failed: j.Failed, Evidence: j.Evidence}
		if j.Errors != nil {
			f.Job.Errors = j.Errors.ID
		}
	}
	if n := op.NeedsFirst; n != nil {
		f.NeedsFirst = &needsFirstJSON{Op: n.Op.ID, Same: n.Same, When: n.When, Evidence: n.Evidence}
	}
	return f
}

func fieldsJSON(fields []FieldFacts) []fieldFactsJSON {
	out := make([]fieldFactsJSON, len(fields))
	for i, f := range fields {
		out[i] = fieldFactsJSON{
			Path: f.Path, ReadOnly: f.ReadOnly, WriteOnly: f.WriteOnly, Computed: f.Computed, ReadAs: f.ReadAs,
			NotNull: f.NotNull, Clear: f.Clear, WriteEnum: f.WriteEnum, Pattern: f.Pattern, Immutable: f.Immutable,
			Omitted: f.Omitted, Whole: f.Whole, Evidence: f.Evidence,
		}
		if r := f.Ref; r != nil {
			out[i].Ref = &refJSON{By: r.By}
			if r.List != nil {
				out[i].Ref.List = r.List.ID
			}
			if len(r.Lists) > 0 {
				out[i].Ref.Lists = map[string]string{}
				for v, list := range r.Lists {
					out[i].Ref.Lists[v] = list.ID
				}
			}
		}
	}
	return out
}
