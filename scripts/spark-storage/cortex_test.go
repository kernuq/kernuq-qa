//go:build !mini

// Copy only to an isolated copy of internal/transport. Read provider specs on
// stdin. No user database or chat is used. Run the real tool dispatch and
// authenticated attachment handler, without depending on LLM tool selection.
package transport

import (
	"bytes"
	"database/sql"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"regexp"
	"strings"
	"testing"
	"time"

	"github.com/kernuq/kernuq/internal/admin"
	"github.com/kernuq/kernuq/internal/coord"
	"github.com/kernuq/kernuq/internal/iam"
	"github.com/kernuq/kernuq/internal/objstore"
	"github.com/kernuq/kernuq/internal/office"
	"github.com/kernuq/kernuq/internal/vfs"
	"github.com/kernuq/kernuq/pkg/ksp"
)

func TestSparkCloudTools(t *testing.T) {
	identity := os.Getenv("KQ_TEST_ID")
	if identity == "" {
		t.Skip()
	}
	var specs map[string]map[string]any
	if !regexp.MustCompile(`^kqqa-[a-z0-9-]{6,36}$`).MatchString(identity) || json.NewDecoder(os.Stdin).Decode(&specs) != nil || len(specs) == 0 {
		t.Fatal("invalid test configuration")
	}
	for name, spec := range specs {
		if !regexp.MustCompile(`^[a-z0-9-]{2,16}$`).MatchString(name) {
			t.Fatal("invalid store alias")
		}
		t.Run(name, func(t *testing.T) {
			record := func(t *testing.T, label string, ok bool, err error) {
				val := map[string]any{"case": name + "." + label, "ok": ok && err == nil, "at": time.Now().UTC().Format(time.RFC3339Nano)}
				if err != nil {
					val["error"] = fmt.Sprintf("%T", err)
					if e, ok := err.(*ksp.Error); ok {
						val["error"] = e.Code
					}
				}
				json.NewEncoder(os.Stdout).Encode(val)
				if !ok || err != nil {
					t.FailNow()
				}
			}
			f := employeeFixture(t)
			g := f.g
			owner := iam.RootOwnerContext(employeeTestRoot, "human://group_hq/usr_founder")
			ctx := admin.WithConsoleCatalog(t.Context(), g.deps.DataDir, g.deps.Prompts)
			local, err := vfs.NewLocalFSNode(g.deps.DataDir)
			record(t, "mount", local != nil, err)
			node := vfs.NewSwappableAssetNode(local)
			coordinator := coord.NewManager()
			defer coordinator.Close()
			g.deps.Admin.SetInfraSubsystems(node, coordinator, g.deps.DataDir)
			id := identity + "-" + name
			binding := "vault://data/storage/" + id
			spec["key_prefix"] = "kernuq-qa/" + id + "/cortex/"
			spec["use_ssl"] = true
			_, err = g.deps.Admin.ConsoleCatalog(ctx, owner, "console.catalog.save", map[string]any{"identifier": id, "title": "QA " + name, "kind": "object_storage", "spec": spec})
			record(t, "save", true, err)
			store, err := g.deps.Admin.ResolveObjectStore(ctx, owner, binding)
			record(t, "resolve", store != nil, err)
			list, err := store.List(ctx, "", 1)
			record(t, "prefix.clean", len(list) == 0, err)
			defer func() {
				node.SwitchToLocal()
				list, err := store.List(ctx, "", 30)
				record(t, "cleanup.empty", len(list) == 0, err)
			}()
			const fileTool = "manage_vfs_and_assets"
			const text = "Cloud file check 2026. 中文核验"
			for _, kind := range []string{"explicit", "text", "docx", "xlsx", "pptx", "pdf"} {
				t.Run(kind, func(t *testing.T) {
					check := func(label string, ok bool, err error) { record(t, kind+"."+label, ok, err) }
					_, err := node.SwitchToCloud(ctx, binding, store, false)
					check("switch", true, err)
					tool := fileTool
					args := map[string]any{"action": "write_text", "filename": "note.txt", "content_text": text}
					explicit := "vfs://oss/" + id + "/report.txt"
					if kind == "explicit" {
						args["uri"] = explicit
					} else if kind != "text" {
						tool = "office_generate"
						args = map[string]any{"title": "Storage QA", "format": kind}
						switch kind {
						case "docx", "pdf":
							args["markdown"] = "# Cloud\n" + text
						case "xlsx":
							args["sheets"] = []any{map[string]any{"name": "QA", "rows": []any{[]any{"Check"}, []any{text}}}}
						case "pptx":
							args["slides"] = []any{map[string]any{"title": "Delivery", "bullets": []any{text}}}
						}
					}
					if kind == "explicit" {
						ok, release, err := coordinator.AcquireLease(ctx, objstore.ObjectLeaseKey(store, "report.txt"), time.Minute)
						check("lease.acquired", ok, err)
						_, err = g.runCortexTool(ctx, owner, tool, args)
						check("lease.blocked", err != nil, nil)
						check("lease.released", true, release(ctx))
					}
					res, err := g.runCortexTool(ctx, owner, tool, args)
					check("tool", res != nil, err)
					m := res.(map[string]any)
					u, err := ksp.ParseURI(m["vfs_uri"].(string))
					check("uri", kind == "explicit" && u.String() == explicit || kind != "explicit" && strings.HasPrefix(u.String(), "vfs://asset/uploads/"+m["asset_id"].(string)+"/"), err)
					key := "asset/" + u.Path
					if kind == "explicit" {
						key = "report.txt"
					}
					deleted := false
					defer func() {
						if !deleted {
							_ = store.Delete(ctx, key)
						}
					}()
					out := receivedOutput(tool, args, res)
					check("receipt", out.Kind == "file" && out.Target == m["asset_id"], nil)
					body, _, err := store.Get(ctx, key)
					check("cloud", body != nil, err)
					raw, err := io.ReadAll(body)
					body.Close()
					check("bytes", len(raw) > 0, err)
					node.SwitchToLocal()
					if tool == fileTool {
						val, err := g.runCortexTool(ctx, owner, fileTool, map[string]any{"action": "read_text", "uri": u.String()})
						check("read", val != nil && val.(map[string]any)["text"] == text && string(raw) == text, err)
					} else if kind == "pdf" {
						check("format", bytes.HasPrefix(raw, []byte("%PDF-")) && bytes.Contains(raw, []byte("%%EOF")), nil)
					} else {
						view, ok := office.Inspect(raw)
						check("format", ok && view.Kind == kind && strings.Contains(string(mustJSONBytes(view)), "Cloud file check"), nil)
						preview, err := g.deps.Admin.ConsoleCatalog(ctx, owner, "console.catalog.preview", map[string]any{"uri": u.String()})
						check("preview", preview != nil && strings.Contains(string(mustJSONBytes(preview)), "Cloud file check"), err)
					}
					var seq int64
					err = g.deps.Store.SubmitAuthoritativeTx(ctx, func(tx *sql.Tx) error {
						r, e := tx.Exec("INSERT INTO console_conversations(human_uri,owner_unit_uri,input,reply,model,created_at_ms) VALUES(?,?,'QA','ready','tool-test',1)", owner.ActorURI, owner.OrgUnitURI)
						if e != nil {
							return e
						}
						seq, e = r.LastInsertId()
						if e != nil {
							return e
						}
						return saveOutputLinks(ctx, tx, seq, []cortexOutput{out, out})
					})
					check("link", true, err)
					cards, err := g.cortexArtifacts(ctx, owner, seq)
					check("card", len(cards) == 1 && cards[0].VFSURI == u.String(), err)
					other := owner
					other.ActorURI = "human://fixture/alice"
					foreign, err := g.cortexArtifacts(ctx, other, seq)
					check("foreign", len(foreign) == 0, err)
					url := f.url + "/chat/artifacts/cortex/" + cards[0].ID
					resp, err := http.Get(url)
					check("http", resp != nil && resp.StatusCode == 200, err)
					got, err := io.ReadAll(resp.Body)
					resp.Body.Close()
					check("download", bytes.Equal(got, raw), err)
					_, err = g.runCortexTool(ctx, owner, fileTool, map[string]any{"action": "delete_file", "uri": u.String()})
					check("remove", true, err)
					_, err = store.Stat(ctx, key)
					check("cloud.gone", objstore.IsNotFound(err), nil)
					deleted = true
					cards, err = g.cortexArtifacts(ctx, owner, seq)
					check("card.gone", len(cards) == 0, err)
					resp, err = http.Get(url)
					check("http.gone", resp != nil && resp.StatusCode == 404, err)
					resp.Body.Close()
				})
			}
		})
	}
}
