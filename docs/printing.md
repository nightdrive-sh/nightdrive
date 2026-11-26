# Printing

A printer that prints without a driver (IPP Everywhere or AirPrint, which most printers since about 2015 do) needs
nothing set up: on the same network it is in the print dialogs of LibreOffice, Firefox and other apps, and prints. A
USB printer that does IPP over USB works the same way.

- **Only the printers of the network you're on.** A network printer isn't added for good. CUPS finds it on the network
  (mDNS) and makes a temporary queue for it when something prints, so at home you see the home printer and at work the
  work one. A printer in another subnet, which mDNS doesn't reach, isn't found.
- **The default printer follows the network.** `nightdrive printers default NAME` makes a printer the default and
  remembers it for the Wi-Fi you're on (by its name, so a new router with the same name keeps it). Back on that Wi-Fi,
  it is the default again. On a cable or a Wi-Fi without a choice of its own, the default is the printer you chose
  last of those here, else the only one here. A printer is known by its name and UUID, not its address. The
  background service `nightdrive-printers` does this; a dialog that keeps its own choice (Firefox) still starts
  with it.
- **Printers that need a driver** (older ones, and models that only take their maker's own format) aren't set up by
  Nightdrive, and the makers' drivers (HPLIP, Brother's) are often for x86 only.
- `nightdrive printers` lists the printers found, with their state and toner or ink, `printers jobs` the jobs
  waiting and `printers cancel --all` cancels them; `printers print FILE` prints from the terminal (README › The
  nightdrive command). A printer it doesn't list on its own network doesn't print without a driver.

Nightdrive installs CUPS, cups-filters (which turns a document into what the printer takes) and ipp-usb; an existing
install gets them with `nightdrive update`, which asks for sudo once. CUPS runs only when an app asks for a printer.
