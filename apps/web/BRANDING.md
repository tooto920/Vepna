# Vepna brand assets

The current temporary identity comes from the raster brand board supplied by
the project owner. The artwork is not redrawn or modified; the generator only
crops the approved variants, removes their presentation backgrounds and
creates the sizes required by browsers and installed web apps.

The exact supplied PNG bytes are preserved at
`brand-source/vepna-temporary-brand-board.png`. This non-public source file is
the default generator input and makes branding builds reproducible without a
machine-specific Downloads path.

All application usage goes through `src/components/brand/brand-logo.tsx` so a
future SVG handoff can replace the temporary PNG files without touching page
layouts.

To regenerate the assets from the original board:

```powershell
npm run brand:generate -- "C:\path\to\Vepna logo"
```

After the source has been imported once, `npm run brand:generate` regenerates
all variants from the preserved copy.

Do not repeatedly resize the generated files. Always regenerate them from the
highest-resolution source board or, preferably, replace the source with the
official SVG exports when they become available.

Set `NEXT_PUBLIC_SITE_URL` to the canonical HTTPS origin in production so the
Open Graph and Twitter image URLs are generated as absolute public URLs.
