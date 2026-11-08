## ADDED Requirements

### Requirement: Mosaic effects drawn on the GPU where the browser can

The client SHALL draw the flames of a fiery area, the ground marks (young and settled, with their glow, sparks and
sheen) and the liquid treatments through a WebGL2 mosaic pass when the browser can (`Mosaic effects fall back to the
canvas` says when it can't), with what `Marks drawn as shapes in the browser`, `Fiery areas burn across the map in the
browser` and `Fresh marks dissolve on liquids in the browser` describe unchanged on screen.

- **No read back:** a step of any of these SHALL NOT read pixels back from a canvas or pick characters in JavaScript.
- **The flames' pace:** the flames SHALL be drawn on every display frame while they burn.
- **The marks' pace:** the marks and the treatments SHALL keep their half samples and their step of 80 ms while young.
- **One set of numbers:** the shader SHALL take the picker's thresholds (0.07, 0.5, 0.62, 0.2) and the dots' radius from
  the same constants as the canvas path.
- **In the map's layers:** a mark's characters SHALL be painted in the marks' slice of each cell, between its background
  and its glyph, on the cell's own rounded edges.
- **Contexts:** a map SHALL make a WebGL context only when it first has something to draw on it, at most two, and SHALL
  give them back when the map goes.

#### Scenario: Flames with no read back

- **WHEN** a `fire` effect burns on the GPU path for ten display frames
- **THEN** ten frames are drawn, one each, and `getImageData` isn't called

#### Scenario: A young mark with no read back

- **WHEN** a fresh `pool` is composed on the GPU path
- **THEN** its raster is uploaded as a texture, its characters are copied into the under-image, and `getImageData` isn't
  called

#### Scenario: A settled mark drawn once

- **WHEN** a settled `pool` is composed twice at the same place on the GPU path
- **THEN** the mosaic pass runs once for it and the second compose blits the cached image

#### Scenario: A treatment with no read back

- **WHEN** a fresh `pool` on a water cell makes a cloud on the GPU path
- **THEN** its source is uploaded once, each step draws a field and mosaic pass, and `getImageData` isn't called

#### Scenario: The same numbers in the shader

- **WHEN** the mosaic shader's source is built
- **THEN** it holds the values of `FAINT`, `SOLID`, `CLEAN`, `DOT` and `DOT_R`

#### Scenario: The same characters as the canvas

- **WHEN** the same `fire` effect at 350 ms, and the same settled `pool`, are drawn on both paths at zoom 1 and at zoom 3
- **THEN** at least 98% of the characters either path drew are of the same kind (none, block or dots), in the same
  places

#### Scenario: No context before it's needed

- **WHEN** a map with no marks and no flames is shown
- **THEN** it has made no WebGL context

#### Scenario: Contexts given back

- **WHEN** a map that drew flames and marks on the GPU path is destroyed
- **THEN** its two contexts are released

### Requirement: Mosaic effects fall back to the canvas

The client SHALL draw an effect on the Canvas 2D path, as it was drawn before the GPU path, when the browser has no
WebGL2, when a context can't be made without a major performance caveat (a software renderer), when a shader doesn't
compile or link, while its context is lost, or when the page's address has `?gpu=0`. On the canvas path the flames SHALL
be drawn at most every 40 ms. An effect under way SHALL go on from the same moment when the path changes.

#### Scenario: No WebGL2

- **WHEN** `getContext("webgl2")` returns null and a `fire` effect burns
- **THEN** the flames are drawn on the 2D canvas and `FireLayer.mosaic` holds their characters

#### Scenario: A software renderer

- **WHEN** a context asked for with `failIfMajorPerformanceCaveat` can't be made
- **THEN** the effect is drawn on the canvas path

#### Scenario: A shader that won't compile

- **WHEN** the mosaic shader fails to compile
- **THEN** the effect is drawn on the canvas path, and one warning goes to the console however many effects follow

#### Scenario: The context lost mid-burn

- **WHEN** the flames' context is lost 200 ms into a `fire` effect
- **THEN** the next frame draws the flames on the 2D canvas at 200 ms and later, the GL canvas is hidden, and no error is
  raised

#### Scenario: The context comes back

- **WHEN** the lost context is restored
- **THEN** the next effect is drawn on the GPU path

#### Scenario: Turned off by hand

- **WHEN** the page's address has `?gpu=0`
- **THEN** no WebGL context is made and every effect is drawn on the canvas path
