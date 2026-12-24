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
- **Settings › Printers** lists the printers here with their state and toner or ink; Enter makes one the default
  (remembered for this Wi-Fi, as `printers default`). Its Jobs shows what waits or prints: Enter or ⌘⌫ twice cancels a
  job; there too, a test page (one sheet, asked first). The [Settings window](settings.md) has the same under System.
- **Notifications.** A job that printed gets a quiet card (no sound) that leaves the list after an hour. A problem
  while a job waits is told once when it starts: out of paper, a paper jam, a door open, out of toner or ink, a full
  output tray, or a printer that hasn't answered for a minute; its card has Cancel job and Open queue (Settings ›
  Printers › Jobs), and goes by itself once the problem clears (paper loaded: printing goes on). A job that couldn't
  print is told, also when only the printer's own record says so; one you canceled isn't. Low toner or ink is told
  once per printer, and again only after a new cartridge (by `nightdrive-printers` too). A printer tells CUPS of a
  problem only while it prints, so an empty tray is told when you print, not before.
- **The top bar** shows a printer while a job waits or prints, with the number of jobs when there are more, breathing
  slowly while one prints, in red while its printer has a problem. A printer here that has stopped (a paper jam, a door open) shows it too, without a
  job; one only out of toner doesn't. Its menu has the printer's state and problems and the jobs: click a job to
  cancel it.
- **Files** prints with ⌘P (or Print in its preview): the printer, from those here with the default picked, copies,
  pages and two-sided where the printer can. PDFs, pictures, texts, and Office documents when LibreOffice is installed.
- **A printer that takes only Apple Raster (URF)**, no PDF, such as Samsung's C43x: Files, `printers print` and Claude
  render the job for it themselves (Ghostscript, on the printer's default paper), as CUPS's own filter leaves the page
  count out and such a printer then fails with "URF Decoding fail". They also keep the job off the sizes a C43x can't
  read (a little over 512 KiB). Other apps' print dialogs still go through CUPS.
- **Printers that need a driver** (older ones, and models that only take their maker's own format) aren't set up by
  Nightdrive, and the makers' drivers (HPLIP, Brother's) are often for x86 only.
- `nightdrive printers` lists the printers found, with their state and toner or ink, `printers jobs` the jobs
  waiting and `printers cancel --all` cancels them; `printers print FILE` prints from the terminal ([The
  nightdrive command](commands.md#network-and-printers)). A printer it doesn't list on its own network doesn't print without a driver.
- **Claude** sees the printers here, their toner and paper and the jobs, and prints a file or cancels a job, but
  only after you allow it on the card, which names the printer and the file's pages (Settings › Claude › Access ›
  Printers). It prints only from the folders it can use (Access › Apps and files), one file at a time.

Nightdrive installs CUPS, cups-filters (which turns a document into what the printer takes) and ipp-usb; an existing
install gets them with `nightdrive update`, which asks for sudo once. CUPS runs only when an app asks for a printer.
