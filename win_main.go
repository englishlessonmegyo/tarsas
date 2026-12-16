package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"mime"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"sync"
	"syscall"
	"time"
)

type ServerController struct {
	mu      sync.Mutex
	engine  *GoGameEngine
	tunnel  *TunnelManager
	srv     *http.Server
	port    int
	running bool
}

func newServerController(pin string) (*ServerController, error) {
	eng, err := newGoGameEngine(pin)
	if err != nil {
		return nil, err
	}
	return &ServerController{
		engine: eng,
		tunnel: &TunnelManager{},
	}, nil
}

func writeJSONResp(w http.ResponseWriter, status int, v any) {
	raw, _ := json.Marshal(v)
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	_, _ = w.Write(raw)
}

func readJSONMap(r *http.Request) map[string]any {
	defer r.Body.Close()
	body, err := io.ReadAll(io.LimitReader(r.Body, 262144))
	if err != nil || len(body) == 0 {
		return map[string]any{}
	}
	var out map[string]any
	if err := json.Unmarshal(body, &out); err != nil || out == nil {
		return map[string]any{}
	}
	return out
}

func serveEmbeddedFile(w http.ResponseWriter, assetPath string) {
	data, err := embeddedAssets.ReadFile(assetPath)
	if err != nil {
		http.NotFound(w, nil)
		return
	}
	ext := strings.ToLower(filepath.Ext(assetPath))
	ctype := mime.TypeByExtension(ext)
	switch ext {
	case ".html":
		ctype = "text/html; charset=utf-8"
	case ".js":
		ctype = "application/javascript; charset=utf-8"
	case ".css":
		ctype = "text/css; charset=utf-8"
	case ".json":
		ctype = "application/json; charset=utf-8"
	}
	if ctype == "" {
		ctype = "application/octet-stream"
	}
	w.Header().Set("Content-Type", ctype)
	w.Header().Set("Cache-Control", "no-cache")
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(data)
}

func buildGameHandler(eng *GoGameEngine) http.Handler {
	mux := http.NewServeMux()

	mux.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		writeJSONResp(w, http.StatusOK, map[string]any{"ok": true})
	})

	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		p := r.URL.Path
		switch p {
		case "/", "/index.html":
			serveEmbeddedFile(w, "static/index.html")
		case "/tanar", "/tanar/", "/teacher", "/teacher/":
			serveEmbeddedFile(w, "static/teacher.html")
		case "/kivetito", "/kivetito/", "/projector", "/projector/":
			serveEmbeddedFile(w, "static/projector.html")
		default:
			if strings.HasPrefix(p, "/static/") {
				rel := strings.TrimPrefix(p, "/static/")
				rel = filepath.ToSlash(filepath.Clean(rel))
				if strings.HasPrefix(rel, "..") {
					http.Error(w, "Forbidden", http.StatusForbidden)
					return
				}
				serveEmbeddedFile(w, "static/"+rel)
				return
			}
			http.NotFound(w, r)
		}
	})

	mux.HandleFunc("/api/events", func(w http.ResponseWriter, r *http.Request) {
		flusher, ok := w.(http.Flusher)
		if !ok {
			http.Error(w, "Streaming unsupported", http.StatusInternalServerError)
			return
		}
		w.Header().Set("Access-Control-Allow-Origin", "*")
		w.Header().Set("Content-Type", "text/event-stream; charset=utf-8")
		w.Header().Set("Cache-Control", "no-cache")
		w.Header().Set("Connection", "keep-alive")
		w.Header().Set("X-Accel-Buffering", "no")

		ch, _ := eng.SubscribeSSE()
		defer eng.UnsubscribeSSE(ch)

		initState := eng.GetPublicState("")
		initRaw, _ := json.Marshal(map[string]any{"version": initState["version"], "state": initState})
		_, _ = fmt.Fprintf(w, "data: %s\n\n", initRaw)
		flusher.Flush()

		ticker := time.NewTicker(12 * time.Second)
		defer ticker.Stop()

		for {
			select {
			case <-r.Context().Done():
				return
			case <-ch:
			drainLoop:
				for {
					select {
					case <-ch:
					default:
						break drainLoop
					}
				}
				snap := eng.GetPublicState("")
				raw, _ := json.Marshal(map[string]any{"version": snap["version"], "state": snap})
				if _, err := fmt.Fprintf(w, "data: %s\n\n", raw); err != nil {
					return
				}
				flusher.Flush()
			case <-ticker.C:
				if _, err := fmt.Fprint(w, ": ping\n\n"); err != nil {
					return
				}
				flusher.Flush()
			}
		}
	})

	mux.HandleFunc("/api/state", func(w http.ResponseWriter, r *http.Request) {
		sid := r.URL.Query().Get("studentId")
		writeJSONResp(w, http.StatusOK, eng.GetPublicState(sid))
	})

	mux.HandleFunc("/api/join", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		body := readJSONMap(r)
		name, _ := body["name"].(string)
		code, _ := body["roomCode"].(string)
		if code == "" {
			code = "XMAS"
		}
		cid, _ := body["clientId"].(string)
		st, errMsg := eng.JoinStudent(name, code, cid)
		if errMsg != "" {
			writeJSONResp(w, http.StatusBadRequest, map[string]any{"error": errMsg})
			return
		}
		writeJSONResp(w, http.StatusOK, map[string]any{"student": st})
	})

	mux.HandleFunc("/api/focus", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		body := readJSONMap(r)
		sid, _ := body["studentId"].(string)
		fs, _ := body["fullscreen"].(bool)
		focused, _ := body["focused"].(bool)
		reason, _ := body["reason"].(string)
		if reason == "" {
			reason = "heartbeat"
		}
		st, errMsg := eng.ReportFocus(sid, fs, focused, reason)
		if errMsg != "" {
			writeJSONResp(w, http.StatusNotFound, map[string]any{"error": errMsg})
			return
		}
		writeJSONResp(w, http.StatusOK, map[string]any{"student": st})
	})

	mux.HandleFunc("/api/roll", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		body := readJSONMap(r)
		sid, _ := body["studentId"].(string)
		roll, errMsg := eng.RollDice(sid)
		if errMsg != "" {
			writeJSONResp(w, http.StatusBadRequest, map[string]any{"error": errMsg})
			return
		}
		writeJSONResp(w, http.StatusOK, map[string]any{"roll": roll})
	})

	mux.HandleFunc("/api/answer", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		body := readJSONMap(r)
		sid, _ := body["studentId"].(string)
		optF, ok := body["optionIndex"].(float64)
		opt := -1
		if ok {
			opt = int(optF)
		}
		res, errMsg := eng.AnswerQuestion(sid, opt)
		if errMsg != "" {
			writeJSONResp(w, http.StatusBadRequest, map[string]any{"error": errMsg})
			return
		}
		writeJSONResp(w, http.StatusOK, map[string]any{"result": res})
	})

	mux.HandleFunc("/api/teacher/login", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		body := readJSONMap(r)
		pin, _ := body["pin"].(string)
		tok := eng.LoginTeacher(pin)
		if tok == "" {
			writeJSONResp(w, http.StatusUnauthorized, map[string]any{"error": "Hibás tanári PIN kód!"})
			return
		}
		writeJSONResp(w, http.StatusOK, map[string]any{"token": tok})
	})

	mux.HandleFunc("/api/teacher/state", func(w http.ResponseWriter, r *http.Request) {
		tok := r.Header.Get("X-Teacher-Token")
		if !eng.IsValidTeacher(tok) {
			writeJSONResp(w, http.StatusUnauthorized, map[string]any{"error": "Tanári belépés szükséges."})
			return
		}
		writeJSONResp(w, http.StatusOK, eng.GetTeacherState())
	})

	mux.HandleFunc("/api/teacher/control", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		tok := r.Header.Get("X-Teacher-Token")
		if !eng.IsValidTeacher(tok) {
			writeJSONResp(w, http.StatusUnauthorized, map[string]any{"error": "Tanári belépés szükséges."})
			return
		}
		body := readJSONMap(r)
		action, _ := body["action"].(string)
		payload, _ := body["payload"].(map[string]any)
		if payload == nil {
			payload = map[string]any{}
		}
		ok, msg := eng.TeacherControl(action, payload)
		if !ok {
			writeJSONResp(w, http.StatusBadRequest, map[string]any{"error": msg})
			return
		}
		writeJSONResp(w, http.StatusOK, map[string]any{"ok": true, "message": msg})
	})

	return mux
}

func (sc *ServerController) Start() error {
	sc.mu.Lock()
	if sc.running {
		sc.mu.Unlock()
		return nil
	}

	var ln net.Listener
	var port int
	var err error
	for p := 8080; p <= 8095; p++ {
		ln, err = net.Listen("tcp", fmt.Sprintf("0.0.0.0:%d", p))
		if err == nil {
			port = p
			break
		}
	}
	if ln == nil {
		ln, err = net.Listen("tcp", "0.0.0.0:0")
		if err != nil {
			sc.mu.Unlock()
			return err
		}
		port = ln.Addr().(*net.TCPAddr).Port
	}

	srv := &http.Server{Handler: buildGameHandler(sc.engine)}
	sc.srv = srv
	sc.port = port
	sc.running = true
	sc.engine.SetPublicURL("")
	sc.mu.Unlock()

	go func() {
		_ = srv.Serve(ln)
	}()

	sc.tunnel.Start(port, func(u string) {
		sc.engine.SetPublicURL(u)
	})
	return nil
}

func (sc *ServerController) Stop() {
	sc.mu.Lock()
	if !sc.running {
		sc.mu.Unlock()
		return
	}
	srv := sc.srv
	sc.srv = nil
	sc.running = false
	sc.engine.SetPublicURL("")
	sc.mu.Unlock()

	sc.tunnel.Stop()
	if srv != nil {
		ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
		_ = srv.Shutdown(ctx)
		cancel()
	}
}

func (sc *ServerController) Status() map[string]any {
	sc.mu.Lock()
	running := sc.running
	port := sc.port
	sc.mu.Unlock()

	pubURL, note := sc.tunnel.Status()
	localURL := ""
	teacherURL := ""
	if running {
		localURL = fmt.Sprintf("http://localhost:%d/", port)
		teacherURL = fmt.Sprintf("http://localhost:%d/tanar", port)
	}
	return map[string]any{
		"running":    running,
		"port":       port,
		"localUrl":   localURL,
		"teacherUrl": teacherURL,
		"publicUrl":  pubURL,
		"tunnelNote": note,
	}
}

func main() {
	pin := os.Getenv("TEACHER_PIN")
	if pin == "" {
		pin = "imi123"
	}
	ctrl, err := newServerController(pin)
	if err != nil {
		fmt.Fprintf(os.Stderr, "Indítási hiba: %v\n", err)
		os.Exit(1)
	}

	// Auto-start game server + public tunnel on launch
	_ = ctrl.Start()

	quitCh := make(chan struct{})
	var quitOnce sync.Once
	triggerQuit := func() {
		quitOnce.Do(func() { close(quitCh) })
	}

	appMux := http.NewServeMux()
	appMux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		serveEmbeddedFile(w, "launcher_ui/launcher.html")
	})
	appMux.HandleFunc("/api/app/status", func(w http.ResponseWriter, r *http.Request) {
		writeJSONResp(w, http.StatusOK, ctrl.Status())
	})
	appMux.HandleFunc("/api/app/start", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		if err := ctrl.Start(); err != nil {
			writeJSONResp(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
			return
		}
		writeJSONResp(w, http.StatusOK, ctrl.Status())
	})
	appMux.HandleFunc("/api/app/stop", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		ctrl.Stop()
		writeJSONResp(w, http.StatusOK, ctrl.Status())
	})
	appMux.HandleFunc("/api/app/open-projector", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		st := ctrl.Status()
		if run, _ := st["running"].(bool); run {
			port, _ := st["port"].(int)
			openURLInBrowser(fmt.Sprintf("http://localhost:%d/kivetito", port))
		}
		writeJSONResp(w, http.StatusOK, map[string]any{"ok": true})
	})
	appMux.HandleFunc("/api/app/quit", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		writeJSONResp(w, http.StatusOK, map[string]any{"ok": true})
		go func() {
			time.Sleep(150 * time.Millisecond)
			triggerQuit()
		}()
	})

	ctrlLn, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		fmt.Fprintf(os.Stderr, "App vezérlő hiba: %v\n", err)
		os.Exit(1)
	}
	ctrlPort := ctrlLn.Addr().(*net.TCPAddr).Port
	ctrlURL := fmt.Sprintf("http://127.0.0.1:%d/", ctrlPort)

	ctrlSrv := &http.Server{Handler: appMux}
	go func() {
		_ = ctrlSrv.Serve(ctrlLn)
	}()

	fmt.Printf("Karácsonyi Kígyós-Létrás Tanári Alkalmazás elindult: %s\n", ctrlURL)

	appCmd, cleanupApp := openDesktopAppWindow(ctrlURL)
	defer cleanupApp()

	if appCmd != nil {
		go func() {
			_ = appCmd.Wait()
			triggerQuit()
		}()
	}

	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, os.Interrupt, syscall.SIGTERM)

	select {
	case <-quitCh:
	case <-sigCh:
	}

	ctrl.Stop()
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	_ = ctrlSrv.Shutdown(ctx)
	cancel()
}
