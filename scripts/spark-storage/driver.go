// Run in an isolated copy of the source module as cmd/qastore. Configuration
// arrives on stdin. Never write credentials, signed URLs or raw cloud errors.
package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"regexp"
	"sort"
	"strings"
	"time"

	"github.com/kernuq/kernuq/internal/drivers/builtin"
	"github.com/kernuq/kernuq/internal/objstore"
	"github.com/kernuq/kernuq/internal/provider"
	"github.com/kernuq/kernuq/internal/vfs"
	"github.com/kernuq/kernuq/pkg/ksp"
)

type fields = map[string]any

var codeOnly = regexp.MustCompile(`<Code>([a-zA-Z0-9_]{1,48})</Code>|HTTP ([0-9]{3})`)

func main() {
	var stores map[string]objstore.Config
	if len(os.Args) != 2 || !regexp.MustCompile(`^kqqa-[a-z0-9-]{6,36}$`).MatchString(os.Args[1]) || json.NewDecoder(os.Stdin).Decode(&stores) != nil {
		panic("invalid isolated run configuration")
	}
	var names []string
	for name := range stores {
		names = append(names, name)
	}
	sort.Strings(names)
	for _, name := range names {
		if !regexp.MustCompile(`^[a-z0-9-]{2,16}$`).MatchString(name) {
			panic("invalid store alias")
		}
		cfg := stores[name]
		cfg.KeyPrefix = "kernuq-qa/" + os.Args[1] + "-" + name + "/"
		if os.Getenv("KQ_VERIFY_EMPTY") != "1" {
			cfg.KeyPrefix += "driver/"
		}
		test(name, cfg)
	}
}

func test(name string, cfg objstore.Config) {
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Minute)
	defer cancel()
	check := func(label string, ok bool, err error) {
		r := fields{"case": name + "." + label, "ok": ok && err == nil, "at": time.Now().UTC().Format(time.RFC3339Nano)}
		if err != nil {
			var k *ksp.Error
			if errors.As(err, &k) {
				r["error"] = k.Code
			} else {
				r["error"] = fmt.Sprintf("%T", err)
			}
			if m := codeOnly.FindStringSubmatch(err.Error()); m != nil {
				r["cause"] = m[1] + m[2]
			}
			for _, tag := range []string{"x509", "TLS", "timeout", "no such host", "connection refused", "context deadline exceeded"} {
				if strings.Contains(err.Error(), tag) {
					r["cause"] = tag
				}
			}
		}
		json.NewEncoder(os.Stdout).Encode(r)
	}
	store, err := objstore.New(cfg)
	check("driver", true, err)
	if err != nil {
		return
	}
	check("ping", true, store.Ping(ctx))
	prior, err := store.List(ctx, "", 1)
	check("prefix.clean", len(prior) == 0, err)
	if err != nil || len(prior) > 0 || os.Getenv("KQ_VERIFY_EMPTY") == "1" {
		return
	}
	const key = "run/qa-file.txt"
	defer func() {
		clean, stop := context.WithTimeout(context.Background(), 40*time.Second)
		defer stop()
		list, le := store.List(clean, "", 40)
		if le != nil {
			check("cleanup.list", false, le)
			return
		}
		for _, x := range list {
			switch x.Key {
			case key, "run/guarded.txt", "run/中文 + 号.txt", "run/blank.dat", "run/put.txt", "asset/report.txt", "run/large.bin":
				check("cleanup.delete", true, store.Delete(clean, x.Key))
			default:
				check("cleanup.unexpected-key", false, nil)
			}
		}
		list, le = store.List(clean, "", 40)
		check("cleanup.empty", len(list) == 0, le)
	}()
	cap := vfs.CapabilityToken{Ring: vfs.Ring0Kernel}
	oss := vfs.NewCloudOSSNode(func(_ context.Context, id string, _ vfs.CapabilityToken) (objstore.BucketStore, error) {
		if id != name {
			return nil, errors.New("unexpected id")
		}
		return store, nil
	})
	uri := func(key string) ksp.URI {
		u, err := ksp.ParseURI("vfs://oss/" + name + "/" + key)
		if err != nil {
			panic("bad QA URI")
		}
		return u
	}
	const body = "Kernuq-2026 核验 / 数据\n"
	write := func(w io.WriteCloser, openErr error, body []byte) error {
		if openErr != nil {
			return openErr
		}
		_, e := w.Write(body)
		ce := w.Close()
		if e != nil {
			return e
		}
		return ce
	}
	read := func(rc io.ReadCloser, e error) ([]byte, error) {
		if e != nil {
			return nil, e
		}
		defer rc.Close()
		return io.ReadAll(io.LimitReader(rc, 11<<20))
	}
	if os.Getenv("KQ_NATIVE_ONLY") == "1" {
		if cfg.Provider != objstore.ProviderQiniu || !strings.HasSuffix(cfg.Endpoint, ".qiniup.com") {
			panic("wrong provider for native QA")
		}
		const demo = "run/guarded.txt"
		st, e := objstore.PutCAS(ctx, store, demo, strings.NewReader(body), -1, "text/plain", "", true)
		check("native.created", st.Size == int64(len(body)), e)
		if e != nil {
			return
		}
		_, e = objstore.PutCAS(ctx, store, demo, strings.NewReader("duplicate"), -1, "text/plain", "", true)
		var reason *ksp.Error
		check("native.repeat", errors.As(e, &reason) && reason.Code == ksp.ErrConflict, nil)
		info, e := store.Stat(ctx, demo)
		check("native.intact", info.Size == st.Size && info.ETag == st.ETag, e)
		link, e := store.PresignPut(ctx, demo, time.Minute)
		check("native.reject-unsupported-put", link == "" && e != nil && strings.Contains(e.Error(), "S3"), nil)
		return
	}
	const guard = "run/guarded.txt"
	_, err = store.Stat(ctx, guard)
	check("guard.absent", objstore.IsNotFound(err), nil)
	_, err = objstore.PutCAS(ctx, store, guard, strings.NewReader(body), -1, "text/plain", "", true)
	check("guard.create", true, err)
	if err == nil {
		_, err = objstore.PutCAS(ctx, store, guard, strings.NewReader("duplicate"), -1, "text/plain", "", true)
		var denied *ksp.Error
		check("guard.repeat", errors.As(err, &denied) && denied.Code == ksp.ErrConflict, nil)
		rs, _, e := store.Get(ctx, guard)
		checked, e := read(rs, e)
		check("guard.intact", string(checked) == body, e)
	}
	w, err := oss.OpenWrite(ctx, uri(key), cap)
	err = write(w, err, []byte(body))
	check("vfs.close", true, err)
	if err != nil {
		return
	}
	st, err := oss.Stat(ctx, uri(key), cap)
	check("vfs.stat", st != nil && st.ByteSize == int64(len(body)), err)
	get, err := read(oss.OpenRead(ctx, uri(key), cap))
	check("vfs.content", string(get) == body, err)
	get, err = read(oss.OpenRead(ctx, uri(key+"?offset=1&length=6"), cap))
	check("vfs.range", string(get) == body[1:7], err)
	for _, item := range []struct {
		key, name string
		data      []byte
	}{
		{"run/中文 + 号.txt", "unicode", []byte(body)},
		{"run/blank.dat", "empty", []byte{}},
		{"run/large.bin", "spool", bytes.Repeat([]byte{0x10, 0x2F, 0xF8, 0x01}, (2<<20)+1)},
	} {
		w, err = oss.OpenWrite(ctx, uri(item.key), cap)
		err = write(w, err, item.data)
		check("vfs."+item.name+".write", true, err)
		if err == nil {
			get, err = read(oss.OpenRead(ctx, uri(item.key), cap))
			check("vfs."+item.name+".read", bytes.Equal(get, item.data), err)
		}
	}
	resolve := func(_ context.Context, id string) (objstore.BucketStore, error) {
		if id != "vault://data/storage/"+name {
			return nil, errors.New("unexpected id")
		}
		return store, nil
	}
	invoke := func(tool string, args fields, guard bool) (fields, error) {
		args["storage_uri"] = "vault://data/storage/" + name
		for _, d := range builtin.BuildObjectStorageTools(resolve, guard) {
			if d.Schema.Name == tool {
				result, _, err := d.Execute(ctx, provider.ToolCallInvocation{Name: tool, Args: args}, "qa", nil)
				return result, err
			}
		}
		return nil, errors.New("tool not registered")
	}
	list, err := invoke("storage_list", fields{"prefix": "run/", "limit": float64(2)}, true)
	check("tool.list", list["count"] == 2, err)
	part, err := invoke("storage_read", fields{"key": key, "max_bytes": float64(6)}, true)
	check("tool.read", part["content"] == body[:6] && part["truncated"] == true, err)
	update := body + "v2"
	a, err := invoke("storage_write", fields{"key": key, "content": update, "content_type": "text/plain"}, false)
	check("tool.write", a["ok"] == true, err)
	after, err := invoke("storage_read", fields{"key": key}, true)
	check("tool.overwrite", after["content"] == update, err)
	_, err = invoke("storage_presign", fields{"key": "run/put.txt", "method": "PUT"}, true)
	check("tool.put-guard", err != nil, nil)
	for _, verb := range []string{"GET", "PUT"} {
		target := key
		if verb == "PUT" {
			target = "run/put.txt"
		}
		opts, err := invoke("storage_presign", fields{"key": target, "method": verb, "ttl_seconds": float64(60)}, false)
		check("tool.presign."+verb, true, err)
		if err != nil {
			continue
		}
		var payload io.Reader
		if verb == "PUT" {
			payload = strings.NewReader(body)
		}
		req, err := http.NewRequestWithContext(ctx, verb, opts["url"].(string), payload)
		if err != nil {
			check("url."+verb, false, err)
			continue
		}
		client := http.Client{Timeout: 20 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
		res, err := client.Do(req)
		if err != nil {
			check("url."+verb, false, err)
			continue
		}
		b, err := read(res.Body, nil)
		check(fmt.Sprintf("url.%s.%d", verb, res.StatusCode), res.StatusCode >= 200 && res.StatusCode < 300 && (verb != "GET" || string(b) == update), err)
		if verb == "PUT" && res.StatusCode >= 200 && res.StatusCode < 300 {
			r, _, err := store.Get(ctx, target)
			actual, re := read(r, err)
			check("url.PUT.content", string(actual) == body, re)
		}
	}
	_, err = oss.Control(ctx, uri(key), "", fields{"op": "remove"})
	check("vfs.remove", true, err)
	_, err = store.Stat(ctx, key)
	var missing *ksp.Error
	check("vfs.gone", errors.As(err, &missing) && missing.Code == ksp.ErrNotFound, nil)
	root, err := os.MkdirTemp("", "qastore-")
	if err != nil {
		check("asset.dir", false, err)
		return
	}
	defer os.RemoveAll(root)
	local, err := vfs.NewLocalFSNode(root)
	if err != nil {
		check("asset.local", false, err)
		return
	}
	asset := vfs.NewSwappableAssetNode(local)
	au, _ := ksp.ParseURI("vfs://asset/report.txt")
	w, err = asset.OpenWrite(ctx, au, cap)
	check("asset.seed", true, write(w, err, []byte(body)))
	migrated, err := asset.SwitchToCloud(ctx, "vault://data/storage/"+name, store, true)
	check("asset.migration", migrated == 1, err)
	if err != nil {
		return
	}
	r, _, err := store.Get(ctx, "asset/report.txt")
	b, re := read(r, err)
	check("asset.migration.content", string(b) == body, re)
	w, err = asset.OpenWrite(ctx, au, cap)
	check("asset.write", true, write(w, err, []byte(update)))
	b, re = read(asset.OpenRead(ctx, au, cap))
	check("asset.read", string(b) == update, re)
	_, err = asset.Control(ctx, au, "", fields{"op": "remove"})
	check("asset.remove", true, err)
	_, err = store.Stat(ctx, "asset/report.txt")
	check("asset.cloud-gone", errors.As(err, &missing) && missing.Code == ksp.ErrNotFound, nil)
}
