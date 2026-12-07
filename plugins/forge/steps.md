# Setting up Forge by hand

Welcome to Nightdrive shows these steps one at a time when you set things up without Claude (plugins/README.md › steps.md).

## Why Forge

Forge prints 3D models without a slicer to learn: drop a model on its window, pick the material and how many, and press
Print. Your prints stay in a library, and the same one comes out again with one key.

It has the settings of one printer so far, the Creality Ender-3 V3 SE. Don't print with another: the file would be made
for the wrong machine.

## OctoPrint

Forge reaches the printer through OctoPrint, a free print server. It runs on a computer the printer is connected to by
USB: a Raspberry Pi, or any computer at home that is on while you print. Its page has the instructions. When you open
OctoPrint in a browser and it shows the printer as connected, go on.

Open: OctoPrint's instructions | https://octoprint.org/download/

## Give Forge its address and key

In OctoPrint, open **Settings** (the wrench) › **Application Keys**, type `Forge` as the name and click **Generate**. Copy
the key.

The button opens Forge's settings. Type the address you open OctoPrint at, such as `http://192.168.1.20:5000`, paste the
key and press Enter. The key goes to this computer's keyring.

Run: Forge's settings | bin/nightforge settings
Done when: bin/nightforge config --json | jq -e '.address != "" and .key'

## Your first print

Open Forge with Hyper D (Caps Lock and D) and drop a model on it: an STL, 3MF, OBJ or STEP file, or the zip it came in.
Printables.com has plenty of free ones. Pick the material that is in the printer and press Enter. Forge asks whether the
bed is empty before it sends anything.

Open: Models on Printables | https://www.printables.com/
