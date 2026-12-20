// Package apicmd builds the CLI's API commands from the operation table in
// sdk/webexops. Each operation becomes `webex <area> <group> <command>`, with a
// flag per parameter and body field.
package apicmd

import (
	"context"
	"encoding/json"
	"fmt"
	"mime"
	"net/http"
	"os"
	"path/filepath"
	"strings"

	"github.com/Cloverhound/webex-cli/internal/aiagent"
	"github.com/Cloverhound/webex-cli/internal/client"
	"github.com/Cloverhound/webex-cli/internal/config"
	"github.com/Cloverhound/webex-cli/internal/output"
	"github.com/Cloverhound/webex-cli/internal/timeutil"
	"github.com/Cloverhound/webex-cli/sdk/webexapi"
	"github.com/Cloverhound/webex-cli/sdk/webexops"
	"github.com/spf13/cobra"
)

// bodyExampleHeading introduces the example body in the help of commands that
// take their body only from --body or --body-file.
const bodyExampleHeading = "Example request body, sent with --body or --body-file " +
	"(a value in angle brackets, such as <string>, gives a field's type; other values are samples):"

// partExampleHeading introduces the example of an upload's JSON form part, whose
// value --body or --body-file gives.
const partExampleHeading = "Example of the form part %s, sent with --body or --body-file " +
	"(a value in angle brackets, such as <string>, gives a field's type; other values are samples):"

// Register adds an area's groups and commands under parent and returns the group
// commands by name, for handwritten commands to join.
func Register(parent *cobra.Command, area string) map[string]*cobra.Command {
	groups := map[string]*cobra.Command{}
	for _, g := range webexops.Groups(area) {
		gc := &cobra.Command{Use: g.Name, Aliases: g.Aliases, Short: g.Summary}
		parent.AddCommand(gc)
		groups[g.Name] = gc
	}
	for _, op := range webexops.Operations(area) {
		groups[op.Group].AddCommand(NewCommand(op))
	}
	return groups
}

// longHelp is an operation's help text: its description, its notes, its
// example body or upload part examples, then the private-API caution, each as a
// paragraph.
func longHelp(op *webexops.Operation) string {
	var sections []string
	for _, s := range []string{op.Description, op.Notes} {
		if s != "" {
			sections = append(sections, s)
		}
	}
	if op.Body != nil && op.Body.Example != "" {
		sections = append(sections, bodyExampleHeading, indentExample(op.Body.Example))
	}
	if op.Upload != nil {
		for _, part := range op.Upload.Parts {
			if part.Example != "" {
				sections = append(sections, fmt.Sprintf(partExampleHeading, part.Name), indentExample(part.Example))
			}
		}
	}
	// Help shows Long in place of Short, so Long leads with the summary when the
	// collection gives no description.
	if op.Description == "" && len(sections) > 0 && op.Summary != "" {
		sections = append([]string{op.Summary}, sections...)
	}
	if op.Private {
		sections = append(sections, aiagent.HelpCaution)
	}
	return strings.Join(sections, "\n\n")
}

// indentExample sets an example off from the help text around it.
func indentExample(example string) string {
	return "  " + strings.ReplaceAll(example, "\n", "\n  ")
}

// flagValues holds a command's flag values by flag name.
type flagValues struct {
	strings map[string]*string
	ints    map[string]*int64
	floats  map[string]*float64
	bools   map[string]*bool
	slices  map[string]*[]string
}

func (v *flagValues) text(flag string) string {
	if p := v.strings[flag]; p != nil {
		return *p
	}
	return ""
}

// NewCommand builds the command for one operation.
func NewCommand(op *webexops.Operation) *cobra.Command {
	values := &flagValues{
		strings: map[string]*string{}, ints: map[string]*int64{}, floats: map[string]*float64{},
		bools: map[string]*bool{}, slices: map[string]*[]string{},
	}
	var last, bodyRaw, bodyFile string
	var skipChecks bool

	c := &cobra.Command{
		Use:     op.Command,
		Aliases: op.Aliases,
		Short:   op.Summary,
		Long:    longHelp(op),
		RunE: func(cmd *cobra.Command, args []string) error {
			if op.Private {
				aiagent.PrivateAPINotice()
			}
			if op.TimeRange != "" && last != "" {
				parse := timeutil.ParseLastISO
				if op.TimeRange == webexops.TimeEpochMs {
					parse = timeutil.ParseLastEpochMs
				}
				from, to, err := parse(last)
				if err != nil {
					return err
				}
				for flag, v := range map[string]string{"from": from, "to": to} {
					if p := values.strings[flag]; p != nil {
						*p = v
					}
				}
			}

			// An empty path flag is sent as its {name}, as the CLI always has.
			call := webexops.Args{Params: map[string]string{}, AllowEmptyPath: true, Org: config.OrgID()}
			for _, p := range op.Params {
				switch {
				case p.Value != "":
				case p.In == webexops.InAgentToken:
					token, err := aiagent.BotToken(values.text(p.Flag))
					if err != nil {
						return err
					}
					call.Params[p.Name] = token
				default:
					call.Params[p.Name] = values.text(p.Flag)
				}
			}
			var bodySummary string
			switch {
			case op.Upload != nil:
				form, err := uploadForm(op.Upload, values, bodyRaw, bodyFile)
				if err != nil {
					return err
				}
				// Diagnostics show a form's summary, not the files in it.
				call.Body, call.ContentType, bodySummary = form.Body, form.ContentType, form.Summary
			case op.Body != nil:
				switch {
				case bodyFile != "":
					data, err := os.ReadFile(bodyFile)
					if err != nil {
						return fmt.Errorf("reading body file: %w", err)
					}
					call.Body = data
				case bodyRaw != "":
					call.Body = []byte(bodyRaw)
				default:
					body, err := bodyFromFlags(cmd, op.Body.Fields, values)
					if err != nil {
						return err
					}
					call.Body = body
				}
				if !skipChecks {
					if err := refuseUntrue(op, call.Body); err != nil {
						return err
					}
				}
			}

			api := client.API(op.Path, bodySummary)
			ctx := context.Background()
			// The SDK returns answers as Webex sends them; what the CLI prints
			// leaves out credentials.
			shown := func(body []byte) []byte { return body }
			if op.Redact {
				shown = aiagent.RedactSecrets
			}
			if op.Paging != nil && config.Paginate() {
				items, err := webexops.All(ctx, api, config.Hosts(), op, call)
				if err != nil {
					return client.CLIError(redactedError(op, err))
				}
				for i := range items {
					items[i] = shown(items[i])
				}
				resp, err := json.Marshal(items)
				if err != nil {
					return err
				}
				return output.Print(resp, http.StatusOK)
			}
			resp, err := webexops.Call(ctx, api, config.Hosts(), op, call)
			if err != nil {
				return client.CLIError(redactedError(op, err))
			}
			return output.Print(shown(resp.Body), resp.Status)
		},
	}

	flags := c.Flags()
	for _, p := range op.Params {
		if p.Value != "" || values.strings[p.Flag] != nil {
			continue
		}
		values.strings[p.Flag] = new(string)
		flags.StringVar(values.strings[p.Flag], p.Flag, "", flagUsage(p.Usage))
		if p.Required {
			c.MarkFlagRequired(p.Flag)
		}
	}
	if op.Body != nil {
		for _, f := range op.Body.Fields {
			if flags.Lookup(f.Flag) != nil {
				continue
			}
			switch f.Type {
			case "int64":
				values.ints[f.Flag] = new(int64)
				flags.Int64Var(values.ints[f.Flag], f.Flag, 0, "")
			case "float64":
				values.floats[f.Flag] = new(float64)
				flags.Float64Var(values.floats[f.Flag], f.Flag, 0, "")
			case "bool":
				values.bools[f.Flag] = new(bool)
				flags.BoolVar(values.bools[f.Flag], f.Flag, false, "")
			case "[]string":
				values.slices[f.Flag] = new([]string)
				flags.StringSliceVar(values.slices[f.Flag], f.Flag, nil, "")
			default:
				values.strings[f.Flag] = new(string)
				flags.StringVar(values.strings[f.Flag], f.Flag, "", "")
			}
		}
		flags.StringVar(&bodyRaw, "body", "", "Raw JSON body")
		flags.StringVar(&bodyFile, "body-file", "", "Path to JSON body file")
		if hasTestedFacts(op.BodyFacts) {
			flags.BoolVar(&skipChecks, "skip-checks", false,
				"Send the body even when it breaks a fact about this API that a live test confirmed")
		}
	}
	if op.Upload != nil {
		for _, part := range op.Upload.Parts {
			if part.Kind == webexops.PartJSON {
				flags.StringVar(&bodyRaw, "body", "", part.Usage)
				flags.StringVar(&bodyFile, "body-file", "", "Path to a file that holds the value of --body")
				continue
			}
			values.strings[part.Flag] = new(string)
			flags.StringVar(values.strings[part.Flag], part.Flag, "", part.Usage)
			if part.Required {
				c.MarkFlagRequired(part.Flag)
			}
		}
	}
	if op.TimeRange != "" {
		flags.StringVar(&last, "last", "", "Time range shorthand (e.g. 1h, 30m, 24h). Sets --from automatically.")
	}
	return c
}

// redactedError is err with credentials removed from its text when the
// operation's answers carry them.
func redactedError(op *webexops.Operation, err error) error {
	if op.Redact {
		return aiagent.RedactError(err)
	}
	return err
}

// uploadForm is an upload's multipart form: each file part from the path its flag
// gives, each text part from its flag, and its JSON part from --body or
// --body-file. A part that is not required and not given is left out.
func uploadForm(upload *webexops.Upload, values *flagValues, bodyRaw, bodyFile string) (webexapi.Multipart, error) {
	var file string
	for _, part := range upload.Parts {
		if part.Kind == webexops.PartFile {
			file = values.text(part.Flag)
		}
	}
	var parts []webexapi.MultipartPart
	for _, part := range upload.Parts {
		switch part.Kind {
		case webexops.PartFile:
			path := values.text(part.Flag)
			if path == "" {
				// Cobra counts --file= as given, so a required flag can still be empty.
				if part.Required {
					return webexapi.Multipart{}, fmt.Errorf("--%s needs a path", part.Flag)
				}
				continue
			}
			data, err := os.ReadFile(path)
			if err != nil {
				return webexapi.Multipart{}, fmt.Errorf("reading --%s: %w", part.Flag, err)
			}
			parts = append(parts, webexapi.MultipartPart{
				FieldName: part.Name, FileName: filepath.Base(path), ContentType: fileType(path, data), Data: data,
			})
		case webexops.PartFileName:
			name := values.text(part.Flag)
			if name == "" && file != "" {
				name = filepath.Base(file)
			}
			if name != "" {
				parts = append(parts, webexapi.MultipartPart{FieldName: part.Name, Data: []byte(name)})
			}
		case webexops.PartText:
			value := values.text(part.Flag)
			if value == "" {
				if part.Required {
					return webexapi.Multipart{}, fmt.Errorf("--%s needs a value", part.Flag)
				}
				continue
			}
			parts = append(parts, webexapi.MultipartPart{FieldName: part.Name, Data: []byte(value)})
		case webexops.PartJSON:
			data := []byte(bodyRaw)
			if bodyFile != "" {
				var err error
				if data, err = os.ReadFile(bodyFile); err != nil {
					return webexapi.Multipart{}, fmt.Errorf("reading body file: %w", err)
				}
			}
			if len(data) == 0 {
				if part.Required {
					return webexapi.Multipart{}, fmt.Errorf("--body or --body-file is required")
				}
				continue
			}
			parts = append(parts, webexapi.MultipartPart{FieldName: part.Name, ContentType: "application/json", Data: data})
		}
	}
	return webexapi.EncodeMultipart(parts)
}

// fileType is a file's content type, from its extension or else its content.
func fileType(path string, data []byte) string {
	if t := mime.TypeByExtension(filepath.Ext(path)); t != "" {
		return t
	}
	return http.DetectContentType(data)
}

// flagUsage is a parameter's description as one line of flag help. Help takes
// the first `word` in a usage as the flag's value name, and Cisco's descriptions
// use backticks only to mark code, so they are dropped.
func flagUsage(description string) string {
	return usageReplacer.Replace(description)
}

// usageReplacer is built once: its table is large, and every API command's
// flags are registered at startup.
var usageReplacer = strings.NewReplacer("\n", " ", "`", "")

// bodyFromFlags is the JSON body of the fields given by flags, or none when no
// field is given. A string or list field is sent when it is not empty, and any
// other field when its flag is set.
func bodyFromFlags(cmd *cobra.Command, fields []webexops.BodyField, values *flagValues) ([]byte, error) {
	body := map[string]any{}
	for _, f := range fields {
		changed := cmd.Flags().Changed(f.Flag)
		switch f.Type {
		case "int64":
			if changed {
				body[f.Name] = *values.ints[f.Flag]
			}
		case "float64":
			if changed {
				body[f.Name] = *values.floats[f.Flag]
			}
		case "bool":
			if changed {
				body[f.Name] = *values.bools[f.Flag]
			}
		case "[]string":
			if v := *values.slices[f.Flag]; len(v) > 0 {
				body[f.Name] = v
			}
		default:
			if v := values.text(f.Flag); v != "" {
				body[f.Name] = v
			}
		}
	}
	if len(body) == 0 {
		return nil, nil
	}
	return json.Marshal(body)
}
