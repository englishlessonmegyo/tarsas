//go:build windows

package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
)

func hideWindowCmd(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{
		HideWindow:    true,
		CreationFlags: 0x08000000, // CREATE_NO_WINDOW
	}
}

func findAppBrowser() string {
	pf86 := os.Getenv("ProgramFiles(x86)")
	pf := os.Getenv("ProgramFiles")
	local := os.Getenv("LOCALAPPDATA")
	candidates := []string{
		filepath.Join(pf86, "Microsoft", "Edge", "Application", "msedge.exe"),
		filepath.Join(pf, "Microsoft", "Edge", "Application", "msedge.exe"),
		filepath.Join(pf, "Google", "Chrome", "Application", "chrome.exe"),
		filepath.Join(pf86, "Google", "Chrome", "Application", "chrome.exe"),
		filepath.Join(local, "Google", "Chrome", "Application", "chrome.exe"),
	}
	for _, c := range candidates {
		if c != "" {
			if _, err := os.Stat(c); err == nil {
				return c
			}
		}
	}
	return ""
}

func openDesktopAppWindow(ctrlURL string) (*exec.Cmd, func()) {
	browser := findAppBrowser()
	if browser != "" {
		tmpDir, err := os.MkdirTemp("", "xmas-snakes-app-*")
		if err == nil {
			cmd := exec.Command(
				browser,
				"--app="+ctrlURL,
				"--user-data-dir="+tmpDir,
				"--window-size=1360,860",
				"--no-first-run",
				"--no-default-browser-check",
			)
			if err := cmd.Start(); err == nil {
				return cmd, func() { _ = os.RemoveAll(tmpDir) }
			}
			_ = os.RemoveAll(tmpDir)
		}
	}
	openURLInBrowser(ctrlURL)
	return nil, func() {}
}

func openURLInBrowser(targetURL string) {
	cmd := exec.Command("rundll32", "url.dll,FileProtocolHandler", targetURL)
	hideWindowCmd(cmd)
	_ = cmd.Start()
}
