title: iPhone and Mac app
description: The BLIN app: lend an iPhone or a Mac to the test network and watch it hold a part of a model.
---
# iPhone and Mac app

The same work as the command line, on a screen: your device joins, receives its layers, and you see each word cross it.

[Get it on the App Store]({{ STORE }})

## Good to know

- **On iPhone**, it works while BLIN is on the screen. It rests when the phone is hot, in Low Power Mode, or below 20% of battery.
- **It shows a test.** Points have no value, and the app has no wallet and no purchases.
- **To free the space**, open Settings in the app and choose to delete the downloaded layers.

[Support](/support.html) answers common questions, and [the privacy policy](/privacy.html) says what the app sends.

## Build it yourself

With Xcode and [XcodeGen](https://github.com/yonaskolb/XcodeGen), from the sources:

```sh
scripts/build_engine_ios.sh
cd ios && xcodegen generate && open BLIN.xcodeproj
```
