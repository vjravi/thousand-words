# Style catalogue (owner: ui-designer + ml-engineer · status: DRAFT)

All styles are abstract. Each style = fixed prompt template + fixed negative prompt + vocabulary slots that
the hash selects from (palette, texture, composition). Templates are part of ENGINE_VERSION.

Rules: no living-artist names, no brand names, no people/faces/text/animals/objects. Generic genre terms only.

| id | Name | Concept | Hash-selected slots |
|---|---|---|---|
| flow-field | Flow Field | Streams of fine lines following an invisible current | palette, density, curvature |
| color-field | Color Field | Large soft-edged blocks of color | palette (2–4 colors), block arrangement |
| marbling | Marbling | Paper-marbling swirls of ink on water | palette, swirl scale |
| ink-bloom | Ink Bloom | Ink diffusing in water, organic plumes | ink colors, bloom count |
| watercolor-wash | Watercolor Wash | Layered translucent washes, paper grain | palette, layering |
| geometric | Geometric | Bold flat shapes, circles, arcs, grids | palette, shape family |
| topographic | Topographic | Contour lines like a terrain map | palette, line spacing |
| stained-glass | Stained Glass | Lead-lined cells of luminous color | palette, cell size |
| nebula | Nebula | Cosmic dust clouds and glow (no stars as objects) | palette, glow intensity |
| crystalline | Crystalline | Faceted shards, refractions | palette, facet scale |
| textile | Textile | Woven/knit abstract pattern texture | palette, weave |
| iridescent | Iridescent | Oil-slick / holographic gradients | hue range, ripple |

Styles are fixed **templates** (OQ-17): changing a template's prompt/vocabulary is an engine change
(new ENGINE_VERSION). Their grid thumbnails are pre-rendered static images, not rendered per user.

v1 target: pick 8 after the spike's quality grid. Each grid tile shows the style rendered from fixed demo
hashes (e.g. SHA-256 of "hashprint demo 1".."4").
