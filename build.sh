#!/bin/zsh
# Builds Talkback.app next to the practice files.
set -e
here=${0:A:h}
folder=${here:h}
bundle=$folder/Talkback.app
mkdir -p $bundle/Contents/MacOS $bundle/Contents/Resources
swiftc -O $here/Talkback.swift -o $bundle/Contents/MacOS/Talkback
cp $here/server.py $here/index.html $here/course.json $here/voice.py $here/AppIcon.icns $bundle/Contents/Resources/
cp -R $here/fonts $here/sounds $bundle/Contents/Resources/
plist=$bundle/Contents/Info.plist
rm -f $plist
for pair in "CFBundleName Talkback" "CFBundleExecutable Talkback" "CFBundleIdentifier local.talkback" \
  "CFBundlePackageType APPL" "CFBundleIconFile AppIcon" "CFBundleShortVersionString 1.0" "LSMinimumSystemVersion 12.0"; do
  /usr/libexec/PlistBuddy -c "Add :${pair%% *} string ${pair#* }" $plist >/dev/null
done
plutil -insert TalkbackFolder -string "$folder" $plist
plutil -insert NSHighResolutionCapable -bool true $plist
plutil -insert NSDocumentsFolderUsageDescription -string "Talkback reads and saves your English practice files." $plist
plutil -insert NSMicrophoneUsageDescription -string "Talkback listens when you click the microphone, so you can practise speaking. Recordings stay on this Mac." $plist
plutil -insert NSCameraUsageDescription -string "Talkback films you when you make a video in the Randomizer. Videos stay on this Mac." $plist
plutil -insert NSAppTransportSecurity -json '{"NSAllowsLocalNetworking":true}' $plist
codesign --force --sign - $bundle
echo "Built $bundle"
