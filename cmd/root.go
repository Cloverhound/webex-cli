package cmd

import (
	"context"
	"errors"
	"fmt"
	"os"
	"regexp"
	"slices"
	"strings"

	"github.com/Cloverhound/webex-cli/internal/appconfig"
	"github.com/Cloverhound/webex-cli/internal/auth"
	"github.com/Cloverhound/webex-cli/internal/client"
	"github.com/Cloverhound/webex-cli/internal/config"
	"github.com/Cloverhound/webex-cli/internal/localconfig"
	"github.com/Cloverhound/webex-cli/internal/output"
	"github.com/Cloverhound/webex-cli/sdk/webexapi"
	"github.com/spf13/cobra"
)

var rootCmd = &cobra.Command{
	Use:          "webex",
	Short:        "Webex CLI — manage Webex APIs",
	Long:         `A command-line interface for Webex APIs — Admin, Calling, Contact Center, Devices, Meetings, and Messaging.`,
	SilenceUsage: true,
	PersistentPreRunE: func(cmd *cobra.Command, args []string) error {
		// Debug mode (set early so auth debug works)
		debug, _ := cmd.Flags().GetBool("debug")
		config.SetDebug(debug)

		// Dry-run mode
		dryRun, _ := cmd.Flags().GetBool("dry-run")
		config.SetDryRun(dryRun)

		// Output format
		format, _ := cmd.Flags().GetString("output")
		output.SetFormat(format)

		// Pagination
		paginate, _ := cmd.Flags().GetBool("paginate")
		config.SetPaginate(paginate)

		// Rate-limit retry controls
		maxRetry, _ := cmd.Flags().GetInt("max-retry")
		config.SetMaxRetry(maxRetry)
		maxRetryTimer, _ := cmd.Flags().GetInt("max-retry-timer")
		config.SetMaxRetryTimer(maxRetryTimer)

		// Load app config early (safe local file read, needed by skipAuth-exempt commands like set-org)
		cfg, err := appconfig.Load()
		if err != nil {
			return fmt.Errorf("loading config: %w", err)
		}

		// Data region for region-specific hosts (Detailed Call History):
		// --region flag > WEBEX_REGION env > config file.
		regionFlag, _ := cmd.Flags().GetString("region")
		if regionFlag == "" {
			regionFlag = os.Getenv("WEBEX_REGION")
		}
		if regionFlag == "" {
			regionFlag = cfg.Region
		}
		if err := setRegion(regionFlag); err != nil {
			return err
		}

		readOnly := readOnlyMode(cfg)
		config.SetReadOnly(readOnly)

		// Skip auth for certain commands
		if skipAuth(cmd) {
			return nil
		}

		// Resolve token
		flagToken, _ := cmd.Flags().GetString("token")
		envToken := os.Getenv("WEBEX_TOKEN")
		userFlag, envUser := requestedUser(cmd)

		result, err := auth.ResolveToken(flagToken, envToken, userFlag, envUser, cfg, readOnly)
		if err != nil {
			return err
		}

		config.SetToken(result.Token)
		config.SetUser(result.UserEmail)

		// Wire up token refresher for refreshable sources
		switch {
		case result.Source == auth.SourceStored && result.UserEmail != "":
			config.TokenRefresher = auth.MakeRefresher(result.UserEmail, result.Token, cfg)
		case result.Source == auth.SourceEnvRefresh:
			config.TokenRefresher = auth.MakeEnvRefresher(result.Token, cfg)
		}

		// Organization: --organization flag > config default org > resolved user's org > default user's org.
		// SetOrgID stores both UUID and base64 formats for downstream use.
		orgFlag, _ := cmd.Flags().GetString("organization")
		if orgFlag != "" {
			config.SetOrgID(orgFlag)
		} else if cfg.DefaultOrgID != "" {
			config.SetOrgID(cfg.DefaultOrgID)
		} else if result.OrgID != "" {
			config.SetOrgID(result.OrgID)
		} else if cfg.DefaultUser != "" {
			// Fallback: use default user's org from config (covers env/flag token sources)
			if userInfo, ok := cfg.Users[cfg.DefaultUser]; ok && userInfo.OrgID != "" {
				config.SetOrgID(userInfo.OrgID)
			}
		}

		// Auto-populate --orgid on CC commands from the resolved org.
		// CC API uses UUID format, so decode any base64 values.
		if f := cmd.Flags().Lookup("orgid"); f != nil {
			if f.Value.String() == "" {
				if config.OrgID() != "" {
					cmd.Flags().Set("orgid", config.OrgID())
				}
			} else {
				cmd.Flags().Set("orgid", config.DecodeOrgID(f.Value.String()))
			}
		}

		ccOrg := requestOrgID(cmd)
		if ccOrg == "" {
			ccOrg = orgKey(config.OrgID())
		}
		ccRegionFlag, _ := cmd.Flags().GetString("cc-region")
		if err := resolveCCRegion(ccRegionFlag, ccOrg, cfg); err != nil {
			return err
		}
		if ccOrg != "" && namedCCRegion(ccRegionFlag, ccOrg, cfg) == "" && topLevel(cmd).Name() == "cc" {
			detectCCRegion(ccOrg)
		}

		// Auto-populate --org-id on non-CC commands from base64 org ID.
		// These APIs require base64 format, so convert if needed.
		if f := cmd.Flags().Lookup("org-id"); f != nil {
			if f.Value.String() == "" {
				if config.OrgIDBase64() != "" {
					cmd.Flags().Set("org-id", config.OrgIDBase64())
				}
			} else {
				// User passed --org-id directly; normalize to base64
				decoded := config.DecodeOrgID(f.Value.String())
				cmd.Flags().Set("org-id", config.EncodeOrgID(decoded))
			}
		}

		return nil
	},
}

// requestedUser returns the --user flag, and otherwise $WEBEX_USER or the
// folder default. Both empty means the configured default user.
func requestedUser(cmd *cobra.Command) (flagUser, envUser string) {
	flagUser, _ = cmd.Flags().GetString("user")
	envUser = os.Getenv("WEBEX_USER")
	if flagUser == "" && envUser == "" {
		if cwd, err := os.Getwd(); err == nil {
			if lcfg, err := localconfig.Load(cwd); err == nil && lcfg != nil {
				envUser = lcfg.User
			}
		}
	}
	return flagUser, envUser
}

// setRegion validates a region value and stores it for region-specific hosts.
func setRegion(region string) error {
	if region == "" {
		config.SetRegion("")
		return nil
	}
	normalized := strings.ToLower(strings.TrimSpace(region))
	if !slices.Contains(config.Regions, normalized) {
		return fmt.Errorf("unknown region %q (valid: %s)", region, strings.Join(config.Regions, ", "))
	}
	config.SetRegion(normalized)
	return nil
}

// resolveCCRegion selects the Contact Center data center for orgID: the one
// namedCCRegion gives, else us1.
func resolveCCRegion(flag, orgID string, cfg *appconfig.Config) error {
	return setCCRegion(namedCCRegion(flag, orgID, cfg))
}

// namedCCRegion is the Contact Center data center given for orgID: --cc-region
// flag > WEBEX_CC_REGION env > the region saved for the org. Empty means none.
func namedCCRegion(flag, orgID string, cfg *appconfig.Config) string {
	region := strings.TrimSpace(flag)
	if region == "" {
		region = strings.TrimSpace(os.Getenv("WEBEX_CC_REGION"))
	}
	if region == "" {
		region = cfg.CCRegions[orgKey(orgID)]
	}
	return region
}

// findCCRegion finds an org's Contact Center data center; tests replace it.
var findCCRegion = func(orgID string) (string, error) {
	return webexapi.FindCCRegion(context.Background(), client.API("/organization/{orgid}", ""), orgID)
}

// detectCCRegion finds the Contact Center data center of an org with none saved,
// points this run at it and saves it for the org. When it cannot be found, the
// run uses DefaultCCRegion, as it would without detection, and saves nothing.
// The region is saved into the config file as it is now, not as this run loaded
// it, since another run may have saved changes during the search; a region saved
// for the org meanwhile is kept and used.
func detectCCRegion(orgID string) {
	region, err := findCCRegion(orgID)
	if err != nil {
		fmt.Fprintf(os.Stderr, "Could not find the Contact Center data center of organization %s, so using %s: %v\n",
			orgID, config.DefaultCCRegion, err)
		return
	}
	latest, err := appconfig.Load()
	if err == nil && latest.CCRegions[orgID] != "" {
		config.SetCCRegion(latest.CCRegions[orgID])
		return
	}
	config.SetCCRegion(region)
	if err == nil {
		if latest.CCRegions == nil {
			latest.CCRegions = map[string]string{}
		}
		latest.CCRegions[orgID] = region
		err = latest.Save()
	}
	if err != nil {
		fmt.Fprintf(os.Stderr, "Found the Contact Center data center of organization %s: %s; could not save it: %v\n", orgID, region, err)
		return
	}
	fmt.Fprintf(os.Stderr, "Found the Contact Center data center of organization %s: %s; saved it (change it with: webex config set cc-region <region> --organization %s)\n",
		orgID, region, orgID)
}

// topLevel is the command under the root that cmd belongs to.
func topLevel(cmd *cobra.Command) *cobra.Command {
	for cmd.HasParent() && cmd.Parent().HasParent() {
		cmd = cmd.Parent()
	}
	return cmd
}

// requestOrgID returns the org a command names with a flag of its own, which can
// differ from the resolved org. Contact Center commands name it in the path
// (--orgid), the body (--org-id, --organization-id) or a header
// (--x-organization-id).
func requestOrgID(cmd *cobra.Command) string {
	for _, name := range []string{"orgid", "org-id", "x-organization-id", "organization-id"} {
		if f := cmd.Flags().Lookup(name); f != nil && f.Changed && f.Value.String() != "" {
			return orgKey(f.Value.String())
		}
	}
	return ""
}

// orgKey is the form saved regions are keyed by: the lower-case UUID, whichever
// form the org ID was given in.
func orgKey(id string) string { return strings.ToLower(config.DecodeOrgID(strings.TrimSpace(id))) }

var orgUUID = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)

// setCCRegion validates a Contact Center data center and points requests at it.
func setCCRegion(region string) error {
	normalized, err := normalizeCCRegion(region)
	if err != nil {
		return err
	}
	config.SetCCRegion(normalized)
	return nil
}

func normalizeCCRegion(region string) (string, error) {
	normalized := strings.ToLower(strings.TrimSpace(region))
	if normalized != "" && !slices.Contains(config.CCRegions, normalized) {
		return "", fmt.Errorf("unknown Contact Center region %q (valid: %s)", region, strings.Join(config.CCRegions, ", "))
	}
	return normalized, nil
}

// configuredOrgID returns the org a command would use, from the flag and the config
// file alone, for commands that run without a login.
func configuredOrgID(cmd *cobra.Command, cfg *appconfig.Config) string {
	if org, _ := cmd.Flags().GetString("organization"); org != "" {
		return orgKey(org)
	}
	if cfg.DefaultOrgID != "" {
		return orgKey(cfg.DefaultOrgID)
	}
	flagUser, envUser := requestedUser(cmd)
	user := flagUser
	if user == "" {
		user = envUser
	}
	if user == "" {
		user = cfg.DefaultUser
	}
	return orgKey(cfg.Users[user].OrgID)
}

// RootCommand returns the root cobra command for external introspection.
func RootCommand() *cobra.Command { return rootCmd }

func Execute() error {
	// Remove "required" from --orgid/--org-id flags on all subcommands.
	// This allows PersistentPreRunE to auto-populate from config/login.
	stripRequiredOrgID(rootCmd)
	// Hide per-command org flags so only --organization is visible in help.
	hideOrgFlags(rootCmd)
	err := rootCmd.Execute()
	if errors.Is(err, client.ErrDryRun) {
		return nil
	}
	return err
}

// stripRequiredOrgID recursively removes the "required" annotation from --orgid and --org-id flags.
func stripRequiredOrgID(cmd *cobra.Command) {
	for _, name := range []string{"orgid", "org-id"} {
		if f := cmd.Flags().Lookup(name); f != nil {
			cmd.Flags().SetAnnotation(name, cobra.BashCompOneRequiredFlag, []string{"false"})
			annotations := f.Annotations
			if annotations != nil {
				delete(annotations, cobra.BashCompOneRequiredFlag)
			}
		}
	}
	for _, child := range cmd.Commands() {
		stripRequiredOrgID(child)
	}
}

// hideOrgFlags recursively hides --orgid and --org-id flags so only --organization is visible.
func hideOrgFlags(cmd *cobra.Command) {
	for _, name := range []string{"orgid", "org-id"} {
		if f := cmd.Flags().Lookup(name); f != nil {
			f.Hidden = true
		}
	}
	for _, child := range cmd.Commands() {
		hideOrgFlags(child)
	}
}

func init() {
	rootCmd.PersistentFlags().String("token", "", "Webex API token (overrides stored login)")
	rootCmd.PersistentFlags().String("output", "json", "Output format: json, table, csv, raw")
	rootCmd.PersistentFlags().Bool("debug", false, "Enable debug logging of HTTP requests")
	rootCmd.PersistentFlags().Bool("paginate", false, "Return every item in a list as one array, reading all its pages; fails with \"incomplete list\" rather than return part of a list")
	rootCmd.PersistentFlags().Bool("dry-run", false, "Print write requests without executing them")
	rootCmd.PersistentFlags().String("user", "", "Use a specific authenticated user (email)")
	rootCmd.PersistentFlags().String("organization", "", "Override organization ID for this command")
	rootCmd.PersistentFlags().String("region", "", "Data region for region-specific APIs: "+strings.Join(config.Regions, ", ")+" (default us)")
	rootCmd.PersistentFlags().String("cc-region", "", "Contact Center data center: "+strings.Join(config.CCRegions, ", ")+" (default: the organization's saved region, else found and saved)")
	rootCmd.PersistentFlags().Int("max-retry", 3, "Max number of 429 retries before giving up (0 = no retries)")
	rootCmd.PersistentFlags().Int("max-retry-timer", 60, "Max total seconds to wait across all 429 retries (0 = unlimited)")

	// On flag errors (unknown flag, bad value), print usage with valid flags.
	// SilenceUsage suppresses Cobra's automatic usage, so we print it ourselves.
	rootCmd.SetFlagErrorFunc(func(cmd *cobra.Command, err error) error {
		cmd.PrintErrf("Error: %s\n\n", err)
		cmd.PrintErr(cmd.UsageString())
		cmd.Root().SilenceErrors = true
		return err
	})
}

// skipAuth returns true for commands that don't need authentication. Only the
// top-level name is matched: generated API subcommands reuse names from the
// exempt list ("update", "login", "logout") and do need a token.
func skipAuth(cmd *cobra.Command) bool {
	if !cmd.HasParent() {
		return true
	}
	switch cmd.Name() {
	case "help", "completion", cobra.ShellCompRequestCmd, cobra.ShellCompNoDescRequestCmd:
		return true
	}

	switch topLevel(cmd).Name() {
	case "login", "logout", "config", "version", "update", "post-install", "agent-setup", "help", "completion":
		return true
	case "mcp":
		// Each tool call runs the CLI in a child process that resolves its own
		// token, so the server can start before anyone has logged in.
		return true
	case "auth":
		// set-org validates the org against the API; token prints it.
		return cmd.Name() != "set-org" && cmd.Name() != "token"
	}

	return false
}
