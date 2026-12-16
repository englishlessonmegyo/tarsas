package main

import "embed"

//go:embed data/questions.json static launcher_ui/launcher.html
var embeddedAssets embed.FS
