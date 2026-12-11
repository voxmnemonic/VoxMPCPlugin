# Starter Gain

An insert effect plugin for Akai MPC standalone hardware, by Vox.

_Describe what the plugin does here. This file is included in the distributable zip._

## Build

```
python tools/build.py plugins/Starter Gain
python tools/package.py plugins/Starter Gain
```

## Project layout

- `plugin.json` - manifest (name, manufacturer, uid). The `uid` must match the C++ `uniqueId`.
- `src/StarterGain.cpp` - the plugin source (parameters and DSP).
- `ui.json` - which parameters appear on the MPC screen, in which order.
- `build/` - build output (the deployable `VOXTECH - VST - Starter Gain` folder lives here).
- `dist/` - zips produced by `package.py`.
