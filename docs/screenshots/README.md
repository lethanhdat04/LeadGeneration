# Portfolio screenshots

The README uses the generated social card at `dashboard/public/og.png`, so missing screenshots never break the project page. Add real dashboard captures here before publishing a case study or Loom thumbnail:

- `01-dashboard-hero.png` — the main dashboard view (stats row + score chart + leads table).
- `02-lead-drawer.png` — the lead detail drawer showing reasoning, hooks, and three email variants.
- `03-campaign-launcher.png` — the ICP form and demo-mode explanation.
- `04-pipeline-progress.png` — an active campaign moving through the six visual stages.

To capture these once `make demo` is running:

```bash
# macOS
cmd+shift+4, area-select the browser
mv ~/Desktop/Screen\ Shot*.png docs/screenshots/01-dashboard-hero.png

# Linux (gnome-screenshot)
gnome-screenshot -a -f docs/screenshots/01-dashboard-hero.png
```

Suggested resolution: 1440×900 or 2880×1800. Use synthetic demo data only, hide browser bookmarks, and keep one consistent window size across all captures.
