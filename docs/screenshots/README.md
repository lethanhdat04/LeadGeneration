# Screenshots

Drop dashboard screenshots here as you take them. The README references:

- `01-dashboard-hero.png` — the main dashboard view (stats row + score chart + leads table).
- `02-lead-drawer.png` — the lead detail drawer showing the three email variants side-by-side.

To capture these once `make demo` is running:

```bash
# macOS
cmd+shift+4, area-select the browser
mv ~/Desktop/Screen\ Shot*.png docs/screenshots/01-dashboard-hero.png

# Linux (gnome-screenshot)
gnome-screenshot -a -f docs/screenshots/01-dashboard-hero.png
```

Suggested resolution: 2880×1800 or any retina-class image. PNG is fine; consider running through `pngquant --quality=70-85` to keep file size sensible.
