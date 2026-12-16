package main

import (
	"bufio"
	"context"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"strings"
	"sync"
	"time"
)

type TunnelManager struct {
	mu      sync.Mutex
	cancel  context.CancelFunc
	proc    *exec.Cmd
	url     string
	note    string
	running bool
	onReady func(string)
}

func findBinary(candidates []string) string {
	for _, c := range candidates {
		if c == "" {
			continue
		}
		if p, err := exec.LookPath(c); err == nil {
			return p
		}
		if _, err := os.Stat(c); err == nil {
			return c
		}
	}
	return ""
}

func appDataDir() string {
	if runtime.GOOS == "windows" {
		if local := os.Getenv("LOCALAPPDATA"); local != "" {
			return filepath.Join(local, "KaracsonyiKigyosLetras")
		}
	}
	if home, err := os.UserHomeDir(); err == nil {
		return filepath.Join(home, ".karacsonyi-kigyos-letras")
	}
	return os.TempDir()
}

func findCloudflared() string {
	exeDir := ""
	if ex, err := os.Executable(); err == nil {
		exeDir = filepath.Dir(ex)
	}
	if runtime.GOOS == "windows" {
		localApp := os.Getenv("LOCALAPPDATA")
		progFiles := os.Getenv("ProgramFiles")
		progFiles86 := os.Getenv("ProgramFiles(x86)")
		return findBinary([]string{
			"cloudflared.exe",
			"cloudflared",
			filepath.Join(exeDir, "cloudflared.exe"),
			filepath.Join(appDataDir(), "cloudflared.exe"),
			filepath.Join(progFiles, "cloudflared", "cloudflared.exe"),
			filepath.Join(progFiles86, "cloudflared", "cloudflared.exe"),
			filepath.Join(localApp, "Microsoft", "WinGet", "Links", "cloudflared.exe"),
		})
	}
	return findBinary([]string{"cloudflared", "/opt/homebrew/bin/cloudflared", "/usr/local/bin/cloudflared"})
}

func downloadCloudflaredWindows(ctx context.Context) (string, error) {
	dir := appDataDir()
	if err := os.MkdirAll(dir, 0755); err != nil {
		return "", err
	}
	dest := filepath.Join(dir, "cloudflared.exe")
	tmp := dest + ".tmp"

	const dlURL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
	client := &http.Client{Timeout: 60 * time.Second}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, dlURL, nil)
	if err != nil {
		return "", err
	}
	resp, err := client.Do(req)
	if err != nil {
		return "", err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return "", fmt.Errorf("HTTP %d", resp.StatusCode)
	}
	f, err := os.Create(tmp)
	if err != nil {
		return "", err
	}
	if _, err := io.Copy(f, resp.Body); err != nil {
		_ = f.Close()
		_ = os.Remove(tmp)
		return "", err
	}
	if err := f.Close(); err != nil {
		_ = os.Remove(tmp)
		return "", err
	}
	if err := os.Rename(tmp, dest); err != nil {
		_ = os.Remove(tmp)
		return "", err
	}
	return dest, nil
}

func findSSH() string {
	if runtime.GOOS == "windows" {
		sysRoot := os.Getenv("SystemRoot")
		if sysRoot == "" {
			sysRoot = `C:\Windows`
		}
		return findBinary([]string{
			"ssh.exe",
			"ssh",
			filepath.Join(sysRoot, "System32", "OpenSSH", "ssh.exe"),
		})
	}
	return findBinary([]string{"ssh", "/usr/bin/ssh"})
}

func waitForTunnelReady(ctx context.Context, rawURL string) bool {
	parsed, err := url.Parse(rawURL)
	if err != nil || parsed.Hostname() == "" {
		return false
	}
	host := parsed.Hostname()
	client := &http.Client{Timeout: 3 * time.Second}
	deadline := time.Now().Add(25 * time.Second)
	for time.Now().Before(deadline) {
		if ctx.Err() != nil {
			return false
		}
		if _, err := net.LookupHost(host); err == nil {
			req, _ := http.NewRequestWithContext(ctx, http.MethodGet, rawURL+"/health", nil)
			if resp, err := client.Do(req); err == nil {
				_ = resp.Body.Close()
				if resp.StatusCode == http.StatusOK {
					return true
				}
			}
		}
		select {
		case <-ctx.Done():
			return false
		case <-time.After(1500 * time.Millisecond):
		}
	}
	return false
}

func (tm *TunnelManager) Start(port int, onReady func(string)) {
	tm.Stop()
	ctx, cancel := context.WithCancel(context.Background())

	tm.mu.Lock()
	tm.cancel = cancel
	tm.running = true
	tm.url = ""
	tm.note = "Alagút előkészítése..."
	tm.onReady = onReady
	tm.mu.Unlock()

	go tm.loop(ctx, port)
}

func (tm *TunnelManager) loop(ctx context.Context, port int) {
	cf := findCloudflared()
	if cf == "" && runtime.GOOS == "windows" {
		tm.mu.Lock()
		tm.note = "⬇️ cloudflared.exe letöltése az online linkhez (egyszeri)..."
		tm.mu.Unlock()
		if downloaded, err := downloadCloudflaredWindows(ctx); err == nil {
			cf = downloaded
		}
	}
	sshBin := findSSH()

	reANSI := regexp.MustCompile(`\x1b\[[0-9;]*[a-zA-Z]`)
	reCF := regexp.MustCompile(`https://[a-zA-Z0-9-]+\.trycloudflare\.com`)
	reLHR := regexp.MustCompile(`https://[a-zA-Z0-9.-]+\.(lhr\.life|localhost\.run)`)

	if cf == "" && sshBin == "" {
		tm.mu.Lock()
		tm.note = "Nincs cloudflared.exe vagy ssh.exe — csak helyi hálózaton érhető el."
		tm.mu.Unlock()
		return
	}

	knownHostsNull := "/dev/null"
	if runtime.GOOS == "windows" {
		knownHostsNull = "NUL"
	}

	for ctx.Err() == nil {
		var cmd *exec.Cmd
		var re *regexp.Regexp
		if cf != "" {
			cmd = exec.CommandContext(ctx, cf, "tunnel", "--protocol", "http2", "--url", fmt.Sprintf("http://localhost:%d", port))
			re = reCF
			tm.mu.Lock()
			tm.note = "Cloudflare alagút kapcsolódás..."
			tm.mu.Unlock()
		} else {
			cmd = exec.CommandContext(
				ctx, sshBin,
				"-o", "StrictHostKeyChecking=no",
				"-o", "UserKnownHostsFile="+knownHostsNull,
				"-o", "ServerAliveInterval=30",
				"-o", "ServerAliveCountMax=3",
				"-o", "ExitOnForwardFailure=yes",
				"-T",
				"-R", fmt.Sprintf("80:localhost:%d", port),
				"nokey@localhost.run",
			)
			re = reLHR
			tm.mu.Lock()
			tm.note = "SSH (localhost.run) alagút kapcsolódás..."
			tm.mu.Unlock()
		}

		hideWindowCmd(cmd)
		stdout, err := cmd.StdoutPipe()
		if err != nil {
			time.Sleep(3 * time.Second)
			continue
		}
		cmd.Stderr = cmd.Stdout

		if err := cmd.Start(); err != nil {
			tm.mu.Lock()
			tm.note = "Alagút indítási hiba: " + err.Error()
			tm.mu.Unlock()
			time.Sleep(3 * time.Second)
			continue
		}

		tm.mu.Lock()
		tm.proc = cmd
		tm.mu.Unlock()

		scanner := bufio.NewScanner(stdout)
		announced := false
		lastErrLine := ""
		for scanner.Scan() {
			if ctx.Err() != nil {
				break
			}
			line := reANSI.ReplaceAllString(scanner.Text(), "")
			if strings.Contains(line, "ERR") || strings.Contains(line, "failed") {
				lastErrLine = strings.TrimSpace(line)
			}
			if m := re.FindString(line); m != "" && !announced {
				if strings.Contains(m, "admin.") || strings.Contains(m, "www.") || strings.Contains(m, "api.trycloudflare") {
					continue
				}
				announced = true
				foundURL := m
				go func(u string) {
					tm.mu.Lock()
					tm.note = "DNS élesítés ellenőrzése..."
					tm.mu.Unlock()
					ready := waitForTunnelReady(ctx, u)
					if ctx.Err() != nil {
						return
					}
					tm.mu.Lock()
					tm.url = u
					if ready {
						tm.note = "✅ Élő publikus link"
					} else {
						tm.note = "⚠️ Link kész (várj pár mp-et, ha a DNS frissül)"
					}
					cb := tm.onReady
					tm.mu.Unlock()
					if cb != nil {
						cb(u)
					}
				}(foundURL)
			}
		}

		_ = cmd.Wait()
		tm.mu.Lock()
		tm.proc = nil
		tm.mu.Unlock()

		if ctx.Err() != nil {
			break
		}
		tm.mu.Lock()
		if lastErrLine != "" {
			tm.note = "Alagút újrapróbálkozás (" + lastErrLine + ")"
		} else {
			tm.note = "Alagút megszakadt, újracsatlakozás..."
		}
		tm.mu.Unlock()
		select {
		case <-ctx.Done():
			return
		case <-time.After(3 * time.Second):
		}
	}
}

func (tm *TunnelManager) Stop() {
	tm.mu.Lock()
	cancel := tm.cancel
	proc := tm.proc
	tm.cancel = nil
	tm.proc = nil
	tm.running = false
	tm.url = ""
	tm.note = ""
	tm.mu.Unlock()

	if cancel != nil {
		cancel()
	}
	if proc != nil && proc.Process != nil {
		_ = proc.Process.Kill()
	}
}

func (tm *TunnelManager) Status() (string, string) {
	tm.mu.Lock()
	defer tm.mu.Unlock()
	return tm.url, tm.note
}
