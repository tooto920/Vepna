# Vepna Design System

Vepna is a professional educational platform for schools,
students, teachers and school administrators.

The visual identity must feel:

- professional
- premium
- modern
- trustworthy
- technically sophisticated
- calm
- human-designed

It must NOT look like:
- a generic AI-generated SaaS
- a copy of Apple's website
- an Apple product clone
- an overly-glassy dashboard
- a template marketplace

## Visual identity

Primary visual language:

- black / white foundation
- restrained grayscale palette
- one controlled accent colour
- subtle borders
- restrained shadows
- medium/small corner radii
- strong typography hierarchy
- generous but systematic spacing

Avoid excessive:
- gradients
- glass effects
- glowing elements
- huge rounded cards
- decorative animations
- floating elements without purpose

## Layout

Use a consistent spacing system.

Preferred base spacing:
4px

Common values:
4, 8, 12, 16, 24, 32, 48, 64, 80

Do not introduce arbitrary spacing values unless necessary.

Components should align to a common grid.

## Typography

Use a locally bundled, properly licensed web font when one is available. The
current shell intentionally uses a system UI fallback so production builds are
fully offline and do not download fonts from a third party. Do not make a
runtime request to a font CDN.

Use a limited type scale.

Body text:
16–17px

Small supporting text:
13–14px

Headings:
20px
24px
32px
40px+

Every text size must have an intentional line-height.

Avoid excessively thin font weights.

Preferred:
400 Regular
500 Medium
600 Semibold
700 Bold

## Interaction

Every interactive element must have an adequate hit area.

Target:
minimum 44x44px for primary touch targets.

Icons may visually be smaller if their clickable container
provides the required hit area.

## Accessibility

Maintain WCAG AA contrast.

Never communicate important information using colour alone.

Support keyboard navigation.

Respect prefers-reduced-motion.

Never make an animation necessary to complete an action.

## Liquid Glass

Liquid Glass-inspired effects may be used only for
functional floating layers.

Good examples:
- navigation
- command menus
- modal surfaces
- floating controls

Do NOT use glass for:
- every card
- every section
- page backgrounds
- educational content
- large amounts of text

Glass should create hierarchy, not decoration.

## Motion

Animations must have a purpose.

Prefer:
- 150–250ms micro-interactions
- subtle opacity/transform transitions
- restrained spring effects

Avoid:
- constant floating animations
- excessive parallax
- animated backgrounds
- animations that delay interaction

Respect:

@media (prefers-reduced-motion: reduce)

## Responsive design

Test at minimum:

375px
390px
768px
1024px
1440px

The application must remain fully usable on:
- phones
- tablets
- laptops
- desktop monitors

## Design rule

When a visual effect conflicts with usability,
usability wins.

When visual complexity conflicts with clarity,
clarity wins.

When an animation conflicts with performance,
performance wins.

When a design choice makes Vepna look like an Apple clone,
remove it.

## AI design rule

Do not redesign existing components unnecessarily.

Before changing a component:

1. inspect its current implementation
2. identify the actual problem
3. make the smallest change that solves it
4. preserve working functionality
5. run tests
6. run lint
7. verify responsive behaviour

Never replace working architecture merely to make
the UI look different.
