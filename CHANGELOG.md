# Changelog

All notable changes to py-pdftools. The releases, with the AppImage, the
Debian package, the RPM, the wheel and the source, are on
[GitHub](https://github.com/nivaca/py-pdftools/releases).

## 1.65.4 — 2027-01-01

- The documentation was revised, in English and in Spanish: plainer wording,
  British spelling and no contractions.
- The Firefox add-on has not changed: its latest version, 1.56.0, is in the
  release of 1.56.0.

## 1.65.3 — 2026-12-31

- **No Flatpak in the releases** any more (1.65.2 has the last one):
  `tools/release.py` makes it only with `--flatpak` (in place of
  `--no-flatpak`). Whoever wants it makes it from the source with
  `tools/bundle-flatpak.py`, as the READMEs, the manuals and
  `packaging/RELEASING.md` say; Help > Check for updates tells a Flatpak
  copy to do so.

## 1.65.2 — 2026-12-31

- A PDF that another program is still writing (LaTeX, a download) no
  longer makes the window fail when it reloads it: MuPDF opens such a file
  repaired and with no pages, and the layout of no pages raised
  `ValueError: max() iterable argument is empty`. The document shown now
  stays as it was, the status bar says the file has no pages yet, and the
  file is read again when it changes once more, whole.

## 1.65.1 — 2026-12-30

- With PyMuPDF 2.3, a rectangle, an ellipse, a text box or a callout
  shrank a little at each save (2 points a side with a border of 4), and
  the annotations changed were written again at the end of the page, in
  the wrong order and out of their layers: PyMuPDF 2.3 gives the
  rectangle of an annotation without the margins of its `/RD`, and the
  border was taken off once more. The rectangle is now read from the
  file's `/Rect` (`pdfdoc.annot_rect`), the same with every PyMuPDF;
  redaction uses it too.
- A window closed right after it opened (the imposition window, the
  arrangement of pages, a toolbar being dragged, the settings) no longer
  shows “Something went wrong” for an object already deleted: the 14
  timers of the program that called a function at the next turn of the
  event loop are now tied to the window they act on, and Qt drops them
  with it.

## 1.65.0 — 2026-12-30

- A document opened from the file manager or the menu while the program
  runs in the background comes to the front on Wayland: the new start hands
  its `XDG_ACTIVATION_TOKEN` to the program running with the files, so that
  KWin brings its window up (it could stay behind the others) and the
  bouncing icon of the start stops at once.
- A document opens sooner (on this machine, the work before its first page
  went from 165 to 88 ms with the manual): its file is opened once, not
  twice (the try of the password is the document shown); the annotations
  of the pages far from the start are read after the first page, not up to
  80 ms of them before it; and the copy they are read from is opened then.
- `config.toml` is no longer parsed again after the program writes it (it
  does at every opening, for the recent documents and the places left at):
  what was written is kept as read; with the places of 300 documents the
  file is 59 KB, and reading it took some 13 ms of each opening.
- PyMuPDF reads a document's bookmarks only when they are asked for
  (`core/lazyoutline.py`), not every time it opens it: the processes that
  draw the pages, which never use them, open the manual in 0.7 ms instead
  of 8.4.
- A document without page labels and without a view of its own on opening
  (most of those not made with LaTeX) is no longer opened a second time,
  with pikepdf, to find that out at each opening (some 12 ms): its catalog,
  in the document already open, says so.
- No filter of events for the whole program any more: the mouse's side
  buttons are caught on each window of the program, and the pen coming
  near the screen by the program's own application
  (`gui/application.py`); the two filters saw every event of every object
  (some 10,000 while a window is built), each through Python. Making a
  window went from about 900 to 550 ms on a slow processor, and the first
  page of a document opened from the file manager came twice as soon.
- The window kept ready in the background is made again only once the
  mouse and the keyboard have been still for a second, not 1.5 s after
  each opening whatever one was doing: making it stopped the pages being
  scrolled for a moment.

## 1.64.0 — 2026-12-17

- **Flattening keeps how annotations look**: one not changed since the
  document was opened is flattened with the drawing the file has, instead
  of being drawn anew by MuPDF, which faded a stamp with a picture,
  smoothed a stroke drawn by hand and lost what another program had drawn;
  an annotation hidden in the PDF (Hidden or NoView) is no longer made
  visible on the page by flattening it.
- Find a command shows the command chosen last on its top row while the
  box is empty, marked “chosen last time”, so that Enter runs it again;
  before, it came first only if it could be used and no other usable one
  outranked it.
- Find a command opens sooner: the first time after a new version it shows
  at once, and the list of settings it also finds is made just after (it
  took half a second or more before the box appeared); the words each
  command is found by are made once for every window and tab, not again in
  each; names without accents are compared without taking them apart.
- **Word 97-2003 documents (`.doc`) become PDFs too**, opened or through
  File > New > New PDF from a document: LibreOffice (from the system or
  from Flathub) makes each a `.docx` first, in a folder of the cache that
  the Flatpak can see, with a profile of its own, and Pandoc goes on as
  with any `.docx`. The file manager offers py-pdftools for them, and
  Help > System check says whether LibreOffice is there.
- **Documents become PDFs in half the time** (File > New > New PDF from
  a document, or a Word or Markdown file opened): LaTeX runs once instead of
  twice when the document has no cross-references, contents list or
  citations, which only a second run fills (a nine-page `.docx`: 4.8 s
  instead of 10.7). The PDF's bookmarks and its links to headings are the
  same.
- Several documents chosen at once in the file manager (Word, Markdown,
  OpenDocument...) all open, each made a PDF in turn; before, only one did.
  The menu entry passes all the files to one start (`%F`), and the program
  in the background opens what it is given one after another, so that a
  file that comes while another is converted waits for it.
- The AppImage opens its window on systems without the X11 libraries that Qt
  6.5 and later needs: on a new Ubuntu 22.04, which has no `libxcb-cursor`,
  `libxcb-icccm`, `libxkbcommon-x11` and five others, it ended at once with
  "no Qt platform plugin could be initialized". It now carries them, from
  Debian 10 (pinned by their SHA-256, with their copyright notices), in
  `opt/x11-libs/`, and `packaging/appimage/x11_libs.py`, at the end of the
  `sitecustomize.py` of its Python, loads each one only when the system
  lacks it (`libxkbcommon` and its x11 library together); the `.deb`, made
  from the AppImage, uses them the same way.
- The Zenodo deposit holds the source of the tag as a `.zip`
  (`py-pdftools-VERSION-source.zip`, made by `git archive`, manuals
  included), with its signature, a signed `SHA256SUMS` and the public key;
  before, it was a `.tar.gz`. `tools/zenodo.py` still takes a deposit with a
  `.tar.gz`, as older drafts have.

## 1.63.0 — 2026-12-17

- File > Open recent checks whether its documents still exist only when it
  opens; before, it did so after every PDF opened, and a recent file on a
  network share that was away could hold up the opening for seconds.

## 1.62.0 — 2026-12-17

- Tools > Word index and `py-pdftools find-words`: “In alphabetical order”
  (`--sort`) orders the detailed report too; before, it ordered only the
  list.
- **Tools > Word index works as in pdf-word-finder 1.7.** The options of
  the report (the page in the file, alphabetical order, detailed, context)
  redraw the result at once, without searching again; those of the search
  search again by themselves, on the text already read. The terms are in
  bold, and each place is highlighted in the fragments of context. The
  document's numbering is shown on opening (“245 pages, numbered i–xii,
  1–233”); a bar counts the pages read, and Cancel (or Esc) stops the
  reading; the summary goes below the result. Ctrl+Enter or F5 searches,
  Ctrl+L reads a list, Ctrl+S and Ctrl+Shift+S save the text and the CSV,
  F1 tells how to write the terms; the options are kept for the next time.

## 1.61.0 — 2026-12-17

### Added

- **View > Page layout > Page by page**: the opposite of Continuous
  scrolling, by name, in a group with it; one of the two is always
  ticked, so that the menu shows how the pages are scrolled.
- The page layout in use is written at the right of the status bar
  ("2 pages side by side · cover apart · page by page"); a click there
  opens the entries of View > Page layout that change it.
- **A fuller tray menu**: besides New window and Quit, the menu of the
  tray icon has Open…, a submenu Recent documents with the documents
  opened last (five at first; Settings > General > Recent documents in the
  tray menu says how many, or none), Settings…, User manual, What's new…
  and About py-pdftools.
- The place marked (Mark this place, Ctrl+M) is a blue line on the scroll
  bar, and while the menu is open Go to the mark, Previous view and Next
  view name the page they go to ("Go to the mark (page 140)").
- The menu of a tool's button (a right click on it) has Keep it chosen,
  the check box of Tool properties at hand, and a tool kept chosen after
  an annotation has a small pin on its button.
- At the first start of a new version, a notice over the pages points to
  Help > What's new, once; Settings > General > After an update, say
  what's new turns it off.
- New keys for the members of families that had none: Shift+F12 for View >
  Panels > Layers (beside the Bookmarks' F12), Alt+Shift+Down and
  Alt+Shift+Up for Next and Previous bookmark (as Alt+Down and Alt+Up for
  the annotations), F2 for File > This file > Rename; in the panel
  Bookmarks, F2 still renames the bookmark.
- File > Tabs has Next tab and Previous tab (Ctrl+Tab, Ctrl+Shift+Tab),
  Close the other tabs, Move to other split view, and the list of the open
  documents (the one shown ticked, those with changes not saved marked *).
- Settings sets in bold the label of each setting that is not as it was at
  first, and Show only what I changed, beside the box that finds a
  setting, dims the others.
- The status bar says, beside the layout, each view setting on that hides
  part of the document and is kept between sessions: "No pictures",
  "Annotations hidden", "Only those listed" (with the panel closed),
  "Reading colours", "Brightness changed", "Turned 90°"; a click on the
  word turns it off.
- View > Page layout has Usual layout, which lays the document out as new
  ones open (upright), and Use this layout for new documents, which makes
  the one shown theirs: each document opens as it was left, and that was
  said nowhere.
- Help > Recent messages (or a click on the status bar) shows the last 30
  messages of the status bar, the newest first, each with its time: they
  went away after a few seconds.
- Print: the tab Options of py-pdftools has Pages, which takes pages and
  ranges ("1-3, 7") instead of the single range of the first tab, The
  pages chosen when several are chosen in the thumbnails, and Preview, the
  sheets as they will come out.
- View > Page layout > Drawing engine changes the engine of the document
  shown only, until it is closed (the others keep that of Settings), and
  File > Document properties says which one draws it.
- A document that opens past its first page says so in a notice ("Opened
  where you left it (page 40)") with Go to the start, and the start goes
  into the history, so Previous view (Alt+Left) goes there too.
- **Scroll the two sides together** (File > Tabs, and the right click on a
  tab): in the split view, the other side follows the one scrolled page by
  page, keeping the pages between them as they were when it was turned on;
  for a translation beside its original.
- **Open a second view** (File > Tabs, and the right click on a tab): the same
  document on the other side of the split view, at the same page, to read
  the notes at the end beside the text; what is annotated, undone or saved
  in either is the same, kept by the first; the pages are changed only in
  the first, and the second follows.

### Changed

- View > Page layout > Right to left is greyed out with one page a row,
  where it changes nothing, as Show cover page already was; its tick is
  kept for the next time pages are side by side.
- View > Page layout has Upright, Turned right, Upside down and Turned
  left, the turn of the view in use ticked (one always is): Rotate view
  only added 90°, and a turned view, kept per document, was said nowhere.
- View > Reading colours > Brightness and contrast is ticked while the
  levels are not the normal ones (they are kept between sessions), and
  Normal brightness and contrast, below it, puts them back without the
  dialog.
- The four fits and Actual size are one group in the View menu, drawn as
  radio marks since only one holds, and Actual size is ticked while the
  zoom is its; in View > Page layout a line sets the views apart from Show
  cover page, Right to left and the toggles under them.
- View > Full screen (F11) is called Present from this page, the pair of
  Present from the first page (Shift+F11), so that Full screen for reading
  (Ctrl+F11) is the only full screen by name; the keys are the same.
- Edit > Select all on this page (Ctrl+A) says, while the menu is open,
  what it will select: Select all the text of this page with Select text,
  Select all the annotations of this page otherwise.
- The find bar and Find and highlight speak alike: the dialog's Ignore
  accents is Match accents, as in the bar, and Match case, Whole words and
  Match accents are the same options in both, ticked as they were left in
  either; the bar has Whole words in its ⋯ menu.
- A search that goes round says so: past the last place found, Next in the
  find bar goes to the first with a round arrow before the count and "From
  the start again" in the status bar ("From the end again" backwards);
  Next and Previous annotation (Alt+Down, Alt+Up) say it in the status bar
  too.
- Zoom in and Zoom out (Ctrl++, Ctrl+-) go to the next value of the zoom
  box's list, so that 87 % goes to 100 % and then 125 %, not to 109 % and
  136 %; Ctrl with the wheel still zooms by any amount.
- New annotations always have an author: with Settings > General > Author
  empty, the full name of the account is written (or its login name), and
  the box shows it in grey.
- Settings > Toolbars lists the toolbars of the mode, ticked while shown,
  and View > Panels ends with the panels of the mode on, under its name
  (Page labels in Foliate, Redaction marks, OCR): a hidden toolbar or a
  closed panel came back only through a right click on a toolbar.
- File > Open recent tells its documents apart: a name two share comes
  with its folder ("notes.pdf [~/Thesis]"), a file no longer there is
  greyed and Remove the missing ones takes it out, and the documents
  pinned on the start screen come first; the right click on the start
  screen also opens a document in a new tab, or its folder.
- Flatten annotations (whether the comments are written), Clean scanned
  pages (its options) and In grey or CMYK (the colours) remember the
  choices of the last time; which annotations and which pages are asked
  anew.

### Fixed

- Ctrl+A (Select all on this page), Ctrl+G (Group) and the other entries
  of Edit that depend on the page or the selection no longer stay greyed
  after the menu was opened: they were greyed as things were then, and
  their keys did nothing until the menu was opened again; with Select
  text, Select all is no longer greyed on a page without annotations.
- Texts that name a key give the one in use: the ⋯ menu of the find bar
  said Find and highlight was Ctrl+F (it is Ctrl+Shift+F; Ctrl+F is the
  bar), and the start screen and three tooltips of Settings named fixed
  keys (Ctrl+Shift+P, Ctrl+O, F1, F4, Ctrl+Q) that a profile of keys or
  Settings > Shortcuts may have changed; a command without a key is named
  without one.
- A document left at Fit height or Fit visible content opens again at it,
  as at Fit page and Fit width (it came back as a bare percentage);
  Settings > Documents > Default zoom offers these two fits as well.
- Without a document, the commands that act on one are greyed (some
  seventy: Fit height, Actual size, Rotate view, Go to page, the copies of
  Save a copy, Export, Protect, Sign, the checks of Tools, Full screen...):
  they did nothing, or said something untrue; the settings of the view
  stay as they were.
- Save a copy > As another PDF version, In grey or CMYK, In reading
  colours, With every font embedded, With text as outlines and Linearized,
  and Export > Pages as images, ask "Save the changes first?" when there
  are unsaved changes, as Reduced file size and With pages as pictures
  already did: they are made from the file as saved, and the changes were
  missing from them without a word.
- Boxes that hold text are sized from the text, not in pixels, so that
  they grow with Settings > Appearance > Interface size: the page box of
  the toolbar (a label such as "xxxviii" was cut), the count of the find
  bar, the multi-line form fields and lists, the comment box and the
  replies, the values of Brightness and contrast and the list of OCR
  languages.
- The page thumbnails and the covers of the start screen are drawn with
  all the pixels of the screen: at a scale of 2 they were drawn at half
  the size and stretched, blurred.

## 1.60.0 — 2026-12-16

- **View > Page layout > Single-page view** (Ctrl+Shift+1): one page a
  row, with no page beside it; it is ticked whenever none of the views
  of pages side by side is, so that the menu always shows the layout in
  use.

## 1.59.0 — 2026-12-14

- A document opened from the file manager, with the program running in
  the background and tabs on, appears about 100 ms sooner: its tab is
  the window kept ready, no longer a new one made at that moment.
- A document opened from the file manager, with the program running in
  the background, reaches it about 100 ms sooner: the start that hands it
  over no longer loads Qt and PyMuPDF to do so. With the change above,
  the first page of the manual is drawn some 115 ms after the click, where
  it took 330.
- The message of a document opened with thousands of annotations no
  longer counts, for a moment, only those read so far.

## 1.58.0 — 2026-12-14

- A document with thousands of annotations opens sooner: the annotations
  of the pages it opens at are read first, and the others a little at a
  time while its first page is drawn (in a document with 5,158, the
  first page in 0.6 s instead of 1.2). Whatever needs them all before
  that (a change, saving, the Annotations panel) has the rest read at
  once.
- Documents with thousands of annotations scroll smoothly: the
  small balloon of an annotation with a comment no longer makes every
  repaint go through all the annotations of the document (a step of the
  scroll in 3 ms instead of 26, of the zoom in 4 instead of 35).
- The program starts sooner (about 80 ms, with a configuration file of
  some size): its settings file is read once, and again only when it
  changes, no longer some fifty times while the window is built.

## 1.57.1 — 2026-12-14

- A window closed just after it opened a document no longer raises an
  error: what waits for its first page since 1.57.0 (the bookmarks and the
  thumbnails), and some other work left for a moment later (packing the
  toolbars after a drag, among others), is dropped with the window. In the
  tests run one after the other, the error's dialog waited for ever.

## 1.57.0 — 2026-12-13

- The Firefox extension keeps a version of its own, raised only when its
  code changes, and comes only with the releases where it changed; the
  notes of the others say which release has the latest.
- A document opens sooner: its pages in view are asked for first, and the
  bookmarks and thumbnails are filled after that (the bookmarks before, if
  something needs them); a document whose only annotations are links is
  drawn from its file, without a copy taken out of its annotations.
- The window is built sooner: what notices a pen near a touch screen is
  set up a moment after the start, so it does not look at the thousands of
  events of building the window.

## 1.56.0 — 2026-12-13

- Tools > Run steps on several files: the bar moves within each step of
  each file, for the steps that can tell how far they are (the colours, the
  outlines, the reading colours, the fonts), and names the part of the step
  it is in. What a long work reports is now kept apart for each thread: work
  run in the window meanwhile does not take the reports of the steps, nor
  they its own.

- Reading scanned pages with OCR, a searchable copy, measuring scanned pages
  before cleaning them and downloading OCR languages show the same box as
  the other long work: the steps (a searchable copy has three: reading,
  writing the text read, writing the file, each weighed by what it should
  take), the count, the time and the time left. A download counts its
  kilobytes, and with several languages each is a step.

- Applying redactions, and checking them, count the pages, and the file
  being written is a step of its own; removing hidden information names its
  two steps; changing the colours and looking for text only covered count
  the pages. Each step weighs what it should take with that document (the
  boxes and the pictures under them, the objects of the file), measured on
  the manual and a scanned book: the bar keeps within a few per cent of the
  time.

## 1.55.0 — 2026-12-13

- A smaller copy, as PDFCraft makes it: a picture shown more than once is
  measured at its largest showing (it was at its smallest, and came out
  blurred where it was shown larger); black-and-white pictures, and those of
  only black and white pixels, are kept as CCITT G4, without loss, and drawn
  at 300 dpi above 450 (not halftones); tiny pictures are not made JPEGs,
  CMYK ones keep their colours, and JPEGs are written with their own Huffman
  tables; thumbnails, alternate pictures, pictures listed but never drawn,
  and LZW and ASCII streams go; lossless pictures get the PNG predictors
  when smaller.
- Long work (a smaller copy, pages as pictures, text as outlines, combining,
  the reading copy, fonts embedded, the copy for small screens) names the
  step it is in, and its bar counts the whole work, each step by its weight,
  instead of filling up with the first step and then standing still while
  the file is written. A smaller copy weighs each step by how long it should
  take with that document (from the sizes of its pictures and streams), and
  its pictures count by their pixels; it no longer decodes every picture
  only to measure its resolution, which kept the bar still for half a minute
  with a scanned book. The box shows the time taken and an estimate of the
  time the step still needs; a step that cannot be measured says so.

## 1.54.0 — 2026-12-11

- The copy for small screens of a scan with OCR: the scan under the text
  is no longer put in as a picture, and the very tall spaces some OCR
  programs write no longer make every line a heading. Pages whose lines run
  across both columns are read one column after the other, and running heads
  are found on turned pages too.
- A setting chooses the default tool (Settings > Documents > Default tool):
  the one a document opens with, in the mode Read, and on entering another
  mode, and the one Escape goes back to from a tool that draws. It is
  Select text at first; Select and Hand are the others. Read used to give
  the Hand, and Escape, Select.
- Text is now selected in the right order on pages stored on their side
  and shown upright (/Rotate), as scans with OCR often are: the columns
  were found in the file's own coordinates, where the lines run down the
  page, so a selection took every other line. Reading by columns and the
  copy for small screens had the same mistake.
- The AppImage's runtime (the small program at its start) is now a fixed
  release too, checked by its SHA-256 each time; appimagetool took it
  from the moving "continuous" release, unchecked.

## 1.53.0 — 2026-12-10

- A document turned into a PDF (Markdown, LaTeX, HTML, reStructuredText,
  Org, a notebook…) can no longer read other files of the computer, nor
  fetch anything from the network: Pandoc reads it in its sandbox, the
  raw LaTeX and HTML it carries are left out, a formula with a command
  that reads files is shown as code, and only the pictures in the
  document's folder are used. Until now a line of LaTeX in such a file
  could put any file the user can read inside the PDF made of it.
- The Firefox extension and its bridge take only PDFs: a file must be
  named `.pdf` as well as start like one, and a PDF asked for from
  elsewhere (the bridge, the command line, another window) is downloaded
  only if it is one, even when the site answers differently the second
  time. Until now a web page could send a document of another kind that
  started with the line of a PDF. With *Open every PDF in py-pdftools*,
  more than three PDFs in a minute from one tab are left to Firefox. The
  page that counts down before opening a PDF acts only on a token of its
  own, used once, so no other page can drive it; a `file:` link to another
  computer is refused.
- Downloads: a redirection from `https` to `http` is refused, a name too
  long for the disk is shortened, and a name that cannot be written stops
  the download with a message instead of an error. The bridge's launcher
  starts Python with `-P`, in the home folder, so that no module of
  Firefox's folder is taken for one of Python's.
- Exports to CSV (annotations, form data) put a `'` before a cell that
  starts with `=`, `+`, `-` or `@`, so that a spreadsheet does not take
  text of a document for a formula; reading form data from CSV takes it
  away again.
- A form's date format with too many fields, or a very long value, could
  keep the program busy for hours; Skim's notes could freeze the window
  with long rich text, or stop it with notes that contain themselves.
  Both are now read in a moment, or refused.
- The password of a protected PDF no longer goes on the command line of
  pdf2iso, Ghostscript, k2pdfopt or qpdf (PDF/A and PDF/X copies, fonts
  embedded, copies for a small screen, the checks for print), where any
  user of the computer could read it: they get a decrypted copy, made in
  a folder only the user can enter and deleted at once.
- A file saved whole kept by mistake only the permissions of a new file:
  one only its owner could read (0600) became readable by everyone
  (0644), and one shared with a group lost that. Every file the program
  replaces now keeps its permissions.
- Without `XDG_RUNTIME_DIR` (after `su`, in some ssh sessions, and always
  on Windows), the socket through which a second start hands its files to
  the program already running had a name another user of the computer
  could take first, and so learn which documents were opened. It is now in
  a folder of the user's own, checked before use, and the program makes
  sure the other end belongs to the same user; on Windows the pipe's name
  has a secret of its own.
- Attachments opened, pages copied and pictures dragged out go to a
  private folder in the user's cache, checked before use, instead of
  folders of fixed names in `/tmp`; the copies are written without
  following links. The entry that starts the program with the session
  quotes its command as desktop entries want.
- Text of a document is shown as plain text everywhere: titles, authors,
  subjects and keywords in the properties, page labels, bookmarks, form
  fields, notes' authors and replies, object values, attachments' names.
  Until now Qt could read some of them as HTML, and show something else
  than what the document says. The rich text of a note loads nothing: a
  picture it named could be read from the disk, or on Windows from
  another computer, which gives away the login.
- Links: an address that is not a web or mail one (another scheme, or a
  file) is always asked before it is opened, with a warning, even when
  Settings has asking off; a link to a file on another computer is not
  followed, nor is a file without an extension that is a program. More
  kinds of files that run something (`.chm`, `.iso`, `.vhd`, documents
  with macros…) are not opened from a link or an attachment. A SyncTeX
  file is followed only to a source that is a file on this computer.
- Building and publishing: the Python and the appimagetool that make the
  AppImage are fixed versions, checked by their SHA-256 each time (until
  now they were downloaded unchecked); the AppImage, the Flatpak and the
  Windows and macOS installers install the exact versions of `uv.lock`,
  checked by their hashes; the tokens of AMO and Zenodo go only to their
  own sites, also when redirected; the RPM's check of its signature fails
  for an RPM without one, and the key it checks with is the one
  published; the actions of the CI are pinned to their commits.
- The installer for Linux and macOS writes the menu entry's command as
  desktop entries want it, whatever the folder's name, and on macOS
  removes only the application it made.

## 1.52.0 — 2026-12-09

- Settings > Scrolling, a new page: the speed of the mouse wheel, its glide
  and how long it lasts, and the speed of the touchpad (until now in
  Performance), with the overlap of Down a screen (until now in Documents).
  New there: the wheel can speed up when it turns fast (up to twice or four
  times as far), and the touchpad can keep going after the fingers leave it,
  slowing down by itself (inertia). One page at a time, the wheel now goes at
  the speed chosen too. Performance keeps Animate zooming.
- On Wayland the mouse wheel was slow, and its speed setting did nothing:
  Qt gives a notch of the wheel the desktop's pixels too (about 15), and
  they were taken for a touchpad's. A notch now goes the wheel's own step
  (three lines of the scroll bar, some 120 pixels), at the speed chosen.
- The release script (`tools/release.py`) makes the tag with
  nicolasvaughan@proton.me, the address of the signing key, as the
  tagger's, so that GitHub shows the tag as verified; the commits keep
  their own address.
- The installer for Linux and macOS is now in Python: `install/install.sh`
  only looks for a Python 3.14 or later (or takes the one of `--python`)
  and runs `install/install.py` with it, which makes the environment, the
  links, the menu entry or the application for macOS, and removes them
  with `--uninstall`, as the shell script did.

## 1.51.0 — 2026-12-05

- Scanning removed: File > New > New PDF from a scanner (SANE's scanimage),
  the button Scan of the start screen, and scanimage in Settings > Programs.
  File > New > New PDF from images still makes a PDF of scanned pictures.

## 1.50.0 — 2026-12-05

- Redact > Apply redactions (Ctrl+Shift+R, also in the right-click menu of a
  mark) removes what is under the marks from the document open, at once,
  after one question: no copy to name, save or open. The marks become plain
  boxes; the result is checked (text still readable, bookmarks that give it
  away), and Undo brings everything back until the document is saved.
  *Also remove hidden information* is now a box of that question. Metadata,
  Remove hidden information and Sanitize document change the document at
  once too. Save redacted copy as PDF/A or PDF/X is gone: File > Save a
  copy does it, after applying.
- Documentation: how to build the installer for Windows, step by step (uv and
  Inno Setup on a new Windows, the source of a version, the command, where
  the `.exe` is), in the README and the manuals; and how to get it without
  Windows, from a fork on GitHub (the workflow *installers*, run by hand,
  leaves it in the artifact `installer-windows`).

## 1.49.0 — 2026-12-04

- Files for print: one that says it is PDF/X, or has a PDF/X output intent,
  keeps its annotations in a separate file, so that the PDF is not changed,
  and what changes the content of its pages (text, pictures, objects,
  stamps, another PDF under or over, cleaning scans, cropping, OCR,
  flattening) asks first, once for the document. A notice says so on
  opening, with a button to treat it as an ordinary file; Settings >
  Annotations > Files for print can also count files with spot colours or
  bleed, or none.
- A PDF whose Info dictionary MuPDF cannot read no longer stops the notice
  shown on opening it.
- A long notice over the pages, with buttons, is no longer cut: its text has
  the whole width and the height it needs, and the buttons go on a row under
  it when the text does not fit on one line beside them.
- Moving, turning, deleting, duplicating or inserting pages no longer writes
  the XMP metadata of the document again: it was laid out anew, without its
  padding, on every such change, though nothing in it had changed.
- An encrypted PDF with an empty stream (a blank page inserted, for one),
  saved whole, is no longer written with that stream damaged (its length
  said 32 bytes, and it had none); other programs had to repair the file.
- tools/printcheck.py, in the source, checks that a file for print comes out
  of the program whole: what differs between two PDFs (content, fonts,
  pictures, colour spaces, overprint, boxes, output intents, metadata, tags;
  every page drawn, and with Ghostscript every plate); with --corpus, it
  makes each change that should leave the pages as they are on copies of the
  PDFs of a folder, and compares them with the originals.
- A PDF whose Info dictionary MuPDF cannot read (a name with a space in it, as
  some publishers' tools write) no longer loses it when it is saved whole (a
  bookmark added, for one): its title, dates, PDF/X version and trapping key
  were left out; it is mended now, with every value.
- A page with form fields, duplicated: the copies are part of the form (a
  widget of a field, one more widget of it; a field that is its own widget,
  a field of its own with a name of its own); before, they were out of it.
- Pages moved, deleted or inserted in a long document no longer leave one flat
  list of pages: Ghostscript, which many printing workflows use, could not draw
  any page after the 1021st of such a list. The page tree is balanced again.
- File > This file > Annotations in a separate file, a toggle, also on a
  toolbar of its own in the mode Annotate (Saving the annotations): it shows
  whether the document open keeps its annotations beside it or in the PDF,
  and switches it at once. It takes the place of the checkbox for this
  document in Settings > Annotations, which applied only when the settings
  were accepted; the one for new documents stays there.
- Firefox extension: Seconds before a PDF is opened in py-pdftools, on its
  options page (0 at first). With Open every PDF in py-pdftools, the tab
  counts down for that time first, with Open it now, Show it in Firefox
  instead and Go back now; then the PDF goes to py-pdftools. The menu item
  and the button still open it at once.

## 1.48.0 — 2026-12-04

- An icon theme whose folders of icons for actions are empty, with no theme it
  inherits that has them, is no longer offered in Settings > Appearance and
  View > Icons, nor used, nor taken as the dark variant of a light theme: such
  a theme gave a dark interface the light icons it links to. ePapirus-Dark is
  one, as a later Papirus leaves it (Papirus removed ePapirus in 2025): choose
  Papirus-Dark.
- The text selected can be highlighted with a note in one step (the
  highlight made and its comment waiting in the panel), replaced, or have
  text inserted after it, from its right click and from the small toolbar
  beside it, which also has Squiggly underline now.
- Text is selected and marked letter by letter, not word by word: a drag
  with Select text, a markup tool or Redact begins and ends at the edges
  between letters nearest to the pointer, so a part of a word can be
  marked; the text of such a mark (in the panel, copied, exported) is only
  the letters marked.
- Alt+drag with a tool that marks text marks a column: the words inside the
  rectangle, line by line, as Select text selects one.
- With Highlight, a drag that starts away from the text draws an area
  highlight, in Highlight's colour; the pointer is a cross there.
- A mark over text can be made to cover other text, keeping its colour,
  comment, replies and status: Mark other text instead… in its right click
  (then select the text; Escape leaves it as it was), or, with the mark
  selected, Mark it with the annotation selected in the menu of the text
  selected. The insert-text mark of a replacement goes to the new end.
- A click of Insert text on text puts its mark at the edge between letters
  nearest to the click, at the foot of the line.
- The insert-text mark (of Insert text, Replace text, and the menu of the
  text selected) has its tip exactly on the baseline of the line, at the
  edge between letters, and it cannot be dragged or moved with the arrows,
  as the marks over text cannot.
- New defaults, those I work with: the program keeps running in the
  background, and File > Quit ends it too; the documents of the last
  session open again; documents open in tabs, with the tabbar shown even
  for one; memory High; thin lines at least a pixel wide; thumbnails kept
  on disk; toolbar icons of 22 points; page labels keep their places when
  pages move; new redaction boxes white, and the redacted copy without
  hidden information. Settings already saved do not change.
- With Insert text, the pointer over text is the text cursor, showing where
  the mark goes; away from the text it stays a cross.

## 1.47.0 — 2026-12-03

- Each release has a Flatpak too, `py-pdftools-VERSION-x86_64.flatpak`: one
  file, installed with `flatpak install --user`, on the Freedesktop runtime
  26.08 (Flatpak downloads it from Flathub if it is not there), and run with
  `flatpak run io.github.nivaca.py-pdftools`, the window or, with a command,
  the command line. In its box it does not reach the programs installed outside
  it (LaTeX, Pandoc, Tesseract, Ghostscript...).
- In the Flatpak, Check for updates says how to install the new one; starting
  with the session and the bridge of the Firefox extension go through
  `flatpak run`; and its windows share one instance, as elsewhere.
- The program's icon in SVG begins with the picture, not with a comment, which
  made AppStream's tools take it for something else.

## 1.46.0 — 2026-12-02

- The options page of the Firefox extension has a list of sites always left to
  Firefox: with *Open every PDF in py-pdftools* on, a PDF from one of them, or
  opened from one of their pages, is shown in Firefox. One per line; a name
  counts for its subdomains too, and `*` stands for any part of a name
  (`*microsoft*`). The menu item and the button still send them to py-pdftools.

## 1.45.1 — 2026-12-02

- The Firefox extension says Firefox for Android 142 is its minimum there,
  the first that knows its declaration of data collection
  (addons.mozilla.org warned about 140). On Android it does nothing anyway:
  Firefox there has no native messaging.

## 1.45.0 — 2026-12-02

- Rename… (File > This file > Rename) is also in the right-click menu of a
  document's tab.
- A document that says it follows PDF/A, PDF/X, PDF/UA or PDF/E (in its XMP
  metadata, or, for older PDF/X, in its document information) says so when it
  opens, in the notice over the pages, with a button to Document properties:
  changes saved in it, annotations included, may make it no longer conform.
  Document properties shows the standards it claims (PDF/A-2b, PDF/X-4…), which
  it did not.
- Settings opens at the tab seen last since the program started (in any of its
  windows), not always at General; a new session starts at General again.

## 1.44.1 — 2026-12-02

- The space behind the pages was light blue (#98acd4) in a window run with
  Qt from pip (a source copy, `pip install`, or the bridge of Firefox
  installed from one) beside a dark KDE theme: that Qt has no KDE style and
  makes up its own dark colour. Now a dark colour that is not darker than
  the window gives way to the window's colour, darkened.
- The Firefox extension needs Firefox 140, the first that knows its declaration
  of data collection (addons.mozilla.org warned about 128).
- The dialog of a download showed the count twice ("120 of 800" and "120 of
  800 KB"): now once, in KB. A download whose size the site does not say
  shows how many KB have come, which it did not show at all.
- A PDF sent from Firefox could abort the window at once, with PySide6
  installed by `pip install --user`: the RPM runs Python with `-sP`, which
  keeps `~/.local` out, but the bridge started the window without them, so
  Qt's parts came from two versions. Every Python the program starts (the
  window from the bridge, PDF/A, imposition, the start at login) now keeps
  the options of the one running.

## 1.44.0 — 2026-12-02

- The Firefox extension hands the address of the PDF to py-pdftools, whose
  window downloads it, with its progress and Cancel, the checks of File >
  Open online PDF and the ClamAV setting. Only when the site does not give
  the PDF without the browser (a login page; its first bytes are asked for,
  without cookies) does Firefox download it, with the site's cookies, as
  before; and always in a private window. A notice then says why Firefox
  downloads it: the site asks to log in (a login page, or 401/403, as
  TUGboat's members' PDFs), or py-pdftools could not reach it.
- A setting of the Firefox extension, *Open every PDF in py-pdftools* (its
  options page, off at first): when a tab is about to show a PDF,
  py-pdftools opens it instead, before Firefox downloads anything, and the
  tab goes back to the page it came from (or closes, if it was opened for
  the PDF). Firefox asks for the permission it needs only when the setting
  is turned on. Private windows and PDFs inside pages are left to Firefox.
  The extension now needs Firefox 128.

## 1.43.0 — 2026-12-02

- File > Open online PDF downloads a PDF from its web address into the
  Downloads folder and opens it; so do an address on the command line
  (`py-pdftools-gui https://…/paper.pdf`) and a link dragged from the
  browser. Only http and https, certificates checked, at most 2 GB, and a
  web page sent in place of the PDF (a login page) refused. A new setting
  (Settings > Documents, off at first) scans the file with ClamAV before it
  opens: a threat is deleted, and a file that could not be scanned is kept
  but not opened. An address downloaded before offers its copy in the
  Downloads folder: open it, or download it again.
- Help > Find a command finds the commands of every mode, not only those of
  the mode in use; one of another mode says which, and choosing it switches
  to that mode and runs it there. The palette also opens and finds sooner:
  what each command is found by is made once, not at every key, and the list
  of settings is kept between runs (its first opening took some 200 ms, now
  some 30). It is also kept from one opening to the next, and menus already
  filled are not filled again: it then opens in some 5 ms. Escape closes it
  (the window's Escape, Deselect all, took the key).
- A Firefox extension, "Open in py-pdftools" (`firefox/`, packed by
  `tools/bundle-firefox.py`): *Open link in py-pdftools* in the menu of
  links, and a button for the PDF shown in the tab. Firefox downloads the
  file, with the site's cookies, and gives it through its native messaging
  to the bridge, which takes only the path of a real PDF, scans it with
  ClamAV if Settings > Documents asks for it, and opens it in the window.
  The RPM and the .deb install the bridge for everyone;
  `py-pdftools firefox-bridge install` installs it for one user (AppImage,
  pip, source). Each release brings the extension signed by Mozilla
  (`tools/amo.py`, unlisted on addons.mozilla.org).
- File > Revert moved into File > This file, beside the other commands for
  the file.
- Closing a window of tabs with its ✕ keeps all its documents to open again
  next time (Settings > General): only the last tab's was kept. Quit already
  kept them all.

## 1.42.3 — 2026-12-02

- A document with many links opens sooner: the links are read with MuPDF's own
  calls, and only the named destinations they use are looked up (the manual,
  with 771 links, read its annotations in 20 ms instead of 45).

## 1.42.2 — 2026-12-01

- Releases are published on GitHub only; the Codeberg repository is no
  longer kept up to date.
- tools/bundle-appimage.py tries the new AppImage by its full path: the try
  runs from another folder, where the relative path of `--output` was not
  found.

## 1.42.1 — 2026-12-01

- Spanish: “línea de comandos”, not “línea de órdenes”, for the command
  line, in the interface and the documentation.

## 1.42.0 — 2026-12-01

- A document opened in place of another no longer hides and shows the
  thumbnails for a moment: the view changed width twice, and on Windows a
  fit could be redone after a zoom set by hand.
- Help > What's new… is written with its ellipsis, as the entries that open a
  window are.
- Nine more themes, in View > Theme and Settings > Appearance: Breeze and
  Breeze dark (KDE's colours), Adwaita and Adwaita dark (GNOME's), Gruvbox
  light and dark, Catppuccin Latte and Mocha, and Dracula; whatever the
  desktop's own theme, and with the dark variant of the icons on the dark
  ones.
- The first page of a document opened with the program comes sooner, by
  some 70 to 80 ms: the names the icon theme lacks are remembered between
  sessions (asking for each one again took up to 13 ms), and the processes
  that draw get ready while they wait (what drawing uses, and the document
  itself, opened while the window opens it).
- tools/bundle-installer.py writes the installers for Windows and macOS in
  build/installers/, no longer in dist/ (which keeps only the packages that
  are published).
- The recent documents on the start screen are off at first (Settings >
  Documents > Show the recent files in a window with no document): drawing
  their first pages kept the program busy some 40 ms each as it started.
  Without them, an empty window shows the buttons of the tasks and how to
  open a document.
- With that setting off, a window with no document no longer fails to
  start (since 1.40.0); and the buttons of the tasks show on the first
  window too.

## 1.41.0 — 2026-12-01

- Several bookmarks can be chosen at once (Shift+click, Ctrl+click, Ctrl+A
  or Select all bookmarks in the panel), and deleted, moved, indented or
  styled together; they stay chosen after a change.
- The thumbnails are evenly spaced: each takes the height of its page, so
  that a landscape or narrow page no longer leaves a wider gap above it.
- A touchpad scrolls exactly as far as the fingers move, evenly: it went
  three times as far, in uneven jumps.
- Settings > Shortcuts > Keys like those of: the keys of Okular, Skim,
  Evince and Papers, or SumatraPDF, for the commands that do the same here,
  taken from their own sources; the usual keys come back with py-pdftools.
- Documents open in the mode Read, whatever mode was in use (Settings >
  General > Open documents in: The mode in use, as before); the same
  document opened again keeps its mode.
- One arrow in Mouse tools for the three ways of selecting: its menu has
  Select (annotations), Select objects (the page's own content) and Select
  text; it shows the one in use. The separate Select and Select objects
  buttons are gone from the toolbars of Annotate and Edit PDF; the keys V,
  Shift+V and X stay.
- Settings > Performance: the speed of the wheel and of the touchpad (in
  per cent), and how long a turn of the wheel glides (smoother or quicker).

## 1.40.0 — 2026-12-01

- The installer for Windows and the disk image for macOS come only with
  some versions now; a release without them says, in the README, what to
  use instead.
- On Windows, File > Save a copy > For a small screen saves again: the
  file just written was still held open, and putting it in place failed.
- On macOS, pinching a touchpad zooms about the fingers: it zoomed about a
  point one toolbar height away.
- The start screen hides the panel of thumbnails: with no document it had
  nothing to show. It comes back with a document, and F7 keeps its setting.
- Clear the list, on the start screen, asks before forgetting the recent
  documents.
- Objects of the page moved with Select objects no longer vanish. A
  picture or a line cut to its own frame, as Google Docs, Chrome and macOS
  write them, kept its frame behind and disappeared; now it takes it along.
  An object taken out of an area the page cuts (a column, the margins) is
  drawn again at the front, free of it. Text can be resized and turned too,
  and anything brought to the front or sent to the back keeps its
  transparency and its clip.
- Edit text keeps the text's own font, size and colour. The new words are
  written in the page's own text, on the same lines: only the lines that
  change are written again, letters left as they were keep their look (a
  word in italics stays so), and what follows does not move. A letter the
  file's font lacks is set in the standard font of its family, for that
  word only. Before, the whole block was set anew, often in another font
  and smaller.
- Edited text never goes past the margins: a paragraph keeps its width, a
  line may grow only to the next column or the edge of the page's text, a
  word too long is broken, and a text that would run below the lowest text
  of the page is not written. A letter a font's subset left out (pdfTeX
  lists widths for them) is no longer drawn as nothing.
- A new bookmark (Ctrl+B) is named in the panel Bookmarks, not in a
  dialog: the panel opens with it, its title ready to be written; Enter
  keeps it, Escape keeps the page's.
- File > New > Split the document… opens the splitting dialog from any mode,
  and the thumbnails' right click has Split the document before these
  pages. With pages chosen, the dialog is set to split before them; the
  way by bookmarks says how many there are of the level chosen, and is off
  in a document without any.
- In the dialog of Split, the first value of each field shows itself (1
  bookmark level, 1 page, 0.1 MB), not "no".
- Edit > Pages, in any mode: all that the thumbnails' right click does
  (rotate, duplicate, delete, move, insert, copy or move to a new PDF,
  split before them, choose pages, OCR...), in the same order, for the
  pages chosen or the page shown.

## 1.39.1 — 2026-12-01

- The help of the settings is up to date: the tray's Quit ends the program
  in the background, and File > Quit too only with its own setting; the
  pen's side button can give a tool while it is held; My comments and the
  thin lines at least one pixel wide are explained. Software centres
  show the mode Edit PDF.

## 1.39.0 — 2026-12-01

- Zoomed in, the frame of the part in view on a thumbnail can be dragged,
  and the view goes with it.
- The text selected, and the picture of an area framed with Picture of an
  area, can be dragged out to another program (the picture also as a PNG
  file); the frame of the area stays on the page after its menu.
- Snapping while drawing: points go to the corners, the middles of the
  edges and the centres of the page, of annotations and of pictures near
  them; Alt draws freely, and Edit > Arrange > Snap while drawing turns it
  off.
- The pen's side button can be a tool while it is held: the eraser,
  Select, Select text or Highlight (Settings > Annotations > Pen side
  button).
- Toolbar buttons are moved on the toolbars themselves: Shift and a drag
  move a button, in its toolbar or to another; dropped off every toolbar,
  it leaves its toolbar.
- View > Reading colours > Brightness and contrast: brightness, contrast and
  gamma of the pages in view, for faded scans (the gamma darkens the greys
  of pale letters, the paper staying white).
- File > Save a copy > In reading colours: a copy whose text and paper are
  in the colours chosen (white on black, yellow on black...), in the file
  itself; the text stays text, and the pictures can keep their colours.
- File > Save a copy > With every font embedded: the fonts the document only
  names, embedded by Ghostscript; the copy is compared with the original
  (pages, text, annotations) and keeps its bookmarks, labels and details.
- Run steps on several files: more steps (crop to the content, grey or CMYK,
  reading colours, embed every font, text as outlines, sanitize, linearize,
  title and author), and Watch a folder: each PDF that arrives there goes
  through the steps.
- View > Zoom > Read by columns (Ctrl+Alt+C): each column of a page, and each
  part across it, as wide as the window in turn; Page Down goes down it,
  then to the next part, then to the next page.
- Pages > Split the photographs on this page: photographs, cards or
  clippings scanned together, each found, straightened and put on a page
  of its own, in a new PDF.
- Sign digitally with a smart card, a USB token or an identity card (PKCS
  #11): the key stays on the card, and its PIN is asked when signing (needs
  python-pkcs11: pip install 'py-pdftools[cards]').
- Touch screens: one finger scrolls the pages with momentum, a quick
  stroke sideways turns the page (one page at a time), and touches are
  ignored while the pen is near the screen.
- File > Save a copy > For a small screen: the text set again for a phone,
  an e-reader or a small tablet, one column, larger letters, no margins,
  running heads or page numbers; scanned books through k2pdfopt, if it is
  installed.
- New form fields, drawn on the page (Form fields > Add a field): text
  fields, check boxes, radio buttons, lists, drop-down lists, dates and
  empty signature fields.
- A new mode, Edit PDF (Ctrl+E), changes the document itself: a click on a
  block of text opens it to change its words, size, colour, font and
  alignment (its own font kept where it can be); new text and pictures are
  written into the pages; pictures are moved, resized, turned, flipped,
  replaced or deleted with Select objects; links and properties too. Each
  change is a step of Undo.

## 1.38.1 — 2026-11-30

- Fixed: with Fedora's PySide6, the program crashed as it ended after pages
  had been copied (Ctrl+C in the thumbnails); the clipboard now lets go of
  them first. This kept 1.38.0 from Copr, and so from the APT repository
  and Zenodo; this version has all of them.

## 1.38.0 — 2026-11-30

- The thumbnails take drags: the chosen pages move where they are dropped
  (with Ctrl, they are copied), a line between two thumbnails shows where;
  PDFs dropped between two insert their pages there. A wide panel shows the
  thumbnails in several columns.
- Pages copied between documents: Ctrl+C in the thumbnails copies the
  chosen pages (with their annotations), Ctrl+V in another document's
  thumbnails inserts them; pages dragged from one document's thumbnails to
  another's are copied there, and a tab comes to the front when they are
  dragged over it.
- Long work (combining, a PDF from pictures, smaller copies, rasterizing,
  outlines, colours, exporting pictures, books as PDFs) shows how far it is,
  "3 of 40" with the file or page being done, and can be cancelled; a new
  file half written is removed, and a file being written over stays as it
  was.
- Crop the pages and Another PDF over or under show the page in view as it
  will be: the crop box with what is cut away darkened, its edges dragged
  to set the margins; the other PDF already over or under the page.
- Drops where they are meant: a picture dropped on a page becomes a stamp
  there; a PDF dropped on an open document asks whether to open it in a
  tab, insert its pages after the page under the pointer, or combine it
  with this document (before, it was opened in its place).
- Settings has a box to find a setting: those that do not match are dimmed,
  the tabs with none greyed, and the tab of the first found is shown; the
  command palette lists the settings too, each opening Settings with it
  found.
- The places found by Find are marked on the scroll bar, where they are in
  the document, the one shown more strongly.
- The start screen offers what can be done without a document: Open,
  Combine files, PDF from pictures, Scan, From a document and Run steps.
- The password of a protected document is asked in a page over the document
  area, which says there if it was wrong, and can be kept in the system's
  keyring (KWallet, GNOME's keyring, the macOS Keychain, the Windows
  Credential Manager): the document then opens without asking. This needs
  the keyring library (python3-keyring, recommended by the Fedora package;
  pip install 'py-pdftools[keyring]').

## 1.37.1 — 2026-11-30

- Smoother zoom: each step of the wheel (or of Ctrl++ and Ctrl+-) is spread
  evenly over its frames, instead of starting with a jump.

## 1.37.0 — 2026-11-30

- File > Quit (Ctrl+Q) closes the windows only when the program keeps
  running in the background: it goes on waiting in the tray, whose Quit
  ends it. A new setting in Settings > General makes File > Quit end it all,
  as before.
- Fixed: in a window of tabs with no document open, Ctrl+Q (and the other
  keys of the window) did nothing: the focus stayed on the window of tabs,
  outside the tab.

## 1.36.0 — 2026-11-30

- Full screen (F11) zooms: Ctrl with the wheel, Ctrl++, Ctrl+-, Ctrl+0;
  zoomed in, the wheel and a drag move about the page, and a click still
  turns it.
- Fixed: zooming in further at the highest zoom (10,000 %) gave an error.

## 1.35.0 — 2026-11-30

- The dialogs of copies and exports (smaller, pages as pictures, export,
  crop, combine, overlay, for printing, PDF from images) remember their
  choices and their size; Defaults puts back those of the start.
- Annotate has a toolbar Colour and width: the palette's colours and three
  widths, which change the annotations chosen, or the tool in use.
- View > Full screen for reading (Ctrl+F11): the menus, toolbars and status
  bar hidden, the pages and every tool as they are; Alt shows the menus,
  Escape or Ctrl+F11 brings everything back. F11 stays the presentation.
- Fixed: pinching to zoom on a Mac touchpad did not keep the place under the
  fingers.
- 1.34.0 came out without its Windows and macOS installers (GitHub never
  gave a machine to the macOS one); this version has both.

## 1.34.0 — 2026-11-30

- Fixed: on Windows, File > This file > Rename failed, since a file held
  open cannot be renamed there: the document is now let go first, and
  opened again under its new name.
- The zoom box says which fit holds (Fit width, Fit page...) instead of a
  percentage, which its tooltip gives, and View > Zoom ticks it.
- Empty panels say how to fill them: Bookmarks, in a document without
  them (Ctrl+B, from the headings, from a text file), and Annotations,
  with the keys of three tools.
- Colours chosen with Other colour… are kept: the last four in the colour
  menus, all of them among the dialog's custom colours, also after the
  program is started again.
- Protect with passwords: a bar under each password says how strong it is
  as it is typed, and an eye in its field shows what was typed.
- The mouse's side buttons (Back and Forward) go back and forth through the
  places jumped to, as Alt+Left and Alt+Right, anywhere in the window.
- Several files dropped on the window, or chosen in File > Open, open
  together: the first in the window, each of the others in a tab of its
  own beside it (before, only the first opened). Open in a new tab takes
  several too, and every kind of document the program opens.
- Go to page from the keyboard: View > Go to > Go to page (Ctrl+Alt+P) puts
  the keyboard in the box of the page, its text chosen (a small dialog if
  its toolbar is hidden). The box takes +5 and -5, 40 %, and a word of a
  bookmark's title, offering the titles as one types; the wheel over it
  turns pages.
- Pinch to zoom on a touchpad or a touch screen, about the fingers.
- Settings > Programs: where each outside program is (LaTeX, Typst, Pandoc,
  Tesseract, Ghostscript, veraPDF, pdftoppm, ddjvu, scanimage, synctex);
  empty, the one of the PATH, shown in grey. Help > System check says
  where LaTeX and the others were found, and warns of a path set there
  where there is no program.
- Shift while drawing: a square or a circle, and a line or an arrow at
  steps of 15°; Ctrl draws a box from its centre.
- With text selected, the key of a markup tool (H, U, S, Q) marks it at
  once, the tool staying as it was; 1 to 9 highlight it in that colour of
  the palette, and the small toolbar of the selection has those colours
  too.
- Undo and Redo say what they would take back or make again ("Undo:
  Rectangle added, page 5"), in the menu and its tooltip; once done, the
  status bar says it, and the annotations brought back are shown, on their
  page, for a moment.
- A notice over the pages says what was just deleted, with an Undo
  button: annotations deleted with Delete (which said nothing), those of a
  page or all of them, and pages.
- A copy made (smaller, for printing, the parts of a split, pages exported,
  a form's copy...) says where it went in a notice with Open in a tab and
  Show in the folder, instead of a line of the status bar alone.
- With Settings > Appearance > Show a hint, the first three times a tool is
  chosen a line over the pages says what the mouse and the keys do with it
  (Shift, Ctrl, Alt, Space...).
- The tool buttons show the colour each will use, in a stripe; the pens'
  pointer is a dot of their colour and width at the zoom, the eraser's a
  ring of its size.
- Help > User manual opens the manual, which now goes with the program (a
  smaller copy, 1.5 MB), in a tab; Shift+F1 opens it at the section of the
  mode in use. A window without recent documents points to it.
- A document opened says what it holds that a hidden panel would show
  (attached files, bookmarks, layers, digital signatures), in a notice
  with a button for each; once a session.
- A file opened from a temporary folder (a mail attachment, /tmp, an
  attachment opened from a PDF) is warned of, with Save as…: the folder
  may be emptied.
- The command palette finds a command by other words for it (merge,
  compress, unlock...) and by its English name; those run last come first,
  and those not usable now are listed in grey, saying why.
- The thumbnails' Choose the pages chooses by number too: odd, even, the
  others (the choice inverted), or a list such as 1-20, !5-7; with several
  chosen, the status bar says which.
- Page sorter: Ctrl+Z and Ctrl+Shift+Z take back and make again each change;
  Alt+Up and Alt+Down move the pages chosen; Ctrl and the wheel change the
  size, which is kept. Ctrl and the wheel change the size of the
  thumbnails too.
- Combine files: To the top, To the bottom, By name (numbers as numbers), Add
  the documents open, the total of pages the PDF will have, and what keeps
  it from being made, in red. New PDF from images has To the top and To
  the bottom too.
- Search results, in a document with bookmarks, groups the places found
  under the chapter they are in, with how many.
- The status bar says always where one is: the chapter, the page of how
  many, and how far into the document. The window bar shows the document's
  title instead of the file's name when the document asks for it.
- The recent documents, in a window without a document, show how far each
  was read (the page of how many, a thin bar), and can be pinned to the top.
- Settings > Documents > Keep the place on the page when turning pages: Next
  page and Previous page show the new page at the same height and side as
  the one left, for reading zoomed in.
- Print: a tab of its own in the print dialog prints without the
  annotations, at the pages' actual size, and turns landscape pages to fill
  a portrait sheet; the printer and the choices are kept.
- Split: a button for each way of splitting, only its field on (before, the
  first field filled won); Choose… for the folder; Insert for the fields of
  the names; and the names the parts will get, said as they are chosen.

## 1.33.0 — 2026-11-30

- Fixed: without a clipboard (a system with no desktop, as the one that
  builds the RPM), opening a window failed, as the check for a picture to
  paste found nothing to ask. So 1.32.0 never reached Copr, the APT
  repository nor the Windows and macOS installers: this version takes its
  changes there.
- Tabs: a tab whose document has changes not saved shows an asterisk
  after its name (and the window's title, while it is in front); it never
  did. A middle click closes a tab; its menu can close the other tabs, or
  those to its right.
- Settings > Shortcuts sets the key of every command of the menus, not
  only of the tools as in 1.32.0 (whose notes said every command): each
  with its place in the menus, a field to find a command or a key, a key
  shared with another command marked red as it is typed.
- Fixed: started from the desktop's menu, the program did not find LaTeX,
  Pandoc or other programs installed in folders that only the shell's
  configuration adds to PATH (a TeX Live in /opt/texlive set in
  config.fish, for instance). It now asks the shells installed (Fish, Zsh,
  Bash) for their PATH, in the background, keeps what it found for the
  next start, and looks in TeX Live's usual folders too.
- The manuals said the pages could be dragged in the thumbnails, which
  they cannot: they now name where they can (the list of pages of Foliate,
  and Tools > Page sorter).
- Fixed: By name, in New PDF from images, sorted the names as text
  (scan_10 before scan_2); numbers are now sorted as numbers.
- Split, and File > Export (pages as pictures, the pictures), no longer
  write over files of the same names without a word: the program asks
  whether to replace them, give the new ones another name, or skip those
  already there.
- A document made a PDF by Pandoc (Markdown, Word, Org...), from File >
  New or by opening it, has its PDF offered beside it, in its folder and
  with its name, instead of in the last folder used.

## 1.32.0 — 2026-11-29

- Tools > Count the words: the words and characters of the selection, of
  the page shown and of the whole document.
- Fixed: on Windows, Make a contents page (and `py-pdftools bookmarks
  contents`) failed, as its temporary file was still held open.
- Document properties: the paper's name (A4, US Letter, landscape) and,
  when the pages differ, each size with how many pages have it; and the
  licence the document declares in its metadata (Creative Commons…).
- View > Page layout > Outline the form fields: an orange frame around each
  field, to see where to write.
- OCR forced: Even the pages with visible text (in the OCR panel, beside
  Read again; `py-pdftools ocr --force`) makes each such page a picture of
  itself and reads it, keeping its annotations and form fields.
- Tools > Pictures and their resolution: each picture with its page, pixels
  and resolution as placed, those that would print blurred in red
  (`py-pdftools audit --pictures --below 300`).
- File > This file: the next or the previous PDF in the folder, by name;
  Rename (it stays open, its annotations apart going with it); and Move to
  the trash, which opens the next one. Open the folder it is in is there
  too.
- A name that says something: when the file is named `download (3).pdf` or
  the like, Save as, the copies and Rename propose the document's title (or
  its largest heading).
- The Bookmarks panel opens again the branches left open, for each
  document, and keeps them open after a change of it.
- Settings > Keybindings… opens the settings at Shortcuts, where the keys of
  every command are changed.
- Delete, with the page thumbnails in focus, deletes the pages chosen (one,
  a range, or here and there), after asking; their menu's Delete asks too.
- View > Page layout > Right to left: pages side by side from the right, as
  a book in Hebrew or Arabic, the arrow keys the other way.
- View > Page layout > Pages at one width: a page wider or narrower than
  most is shown at their width, and drawn sharp at it.
- View > Page layout > Outline the page boxes: the paper, bleed, trim and art
  boxes each page declares, dotted, each in its colour.
- File > Save a copy: With form fields locked (read-only, their values
  kept) or unlocked, and Without its digital signatures (the signature
  fields emptied, to sign again); `py-pdftools form lock`, `unlock`,
  `unsign`.
- Fill from a table (the Form fields panel; `py-pdftools form fill-many`):
  the form filled once for each row of a CSV or JSON table, a PDF each,
  named after a column, or all in one.
- File > Save a copy > For printing (`py-pdftools for-print`): the page boxes
  drawn, a draft without pictures, thin lines thickened, the text (and the
  lines) in black, other colours kept.
- Settings > Performance > Show thin lines at least one pixel wide: the
  hairlines of tables and drawings do not vanish when zoomed out.
- View > Page layout > Hide the pictures: the pages drawn with their text and
  drawings only.
- Ctrl+V pastes a picture copied in another program as a stamp, in the
  middle of the page, at most half its width.
- Spelling in the fields of several lines of forms (the Form fields panel),
  with the dictionary's suggestions on the right click.
- Print this area (the menu of Picture of an area): only the area, fitted to
  the sheet.
- Choose the pages (the thumbnails' right click): the blank ones, those with
  pictures, without text, lying across, or containing a word; then Delete
  deletes them.
- OCR: a mark for each page read, the share of its words read with
  confidence; the pages read poorly are named and chosen in the thumbnails
  (`py-pdftools ocr --report` prints the marks).
- Split: the names of the parts from a pattern ({name}, {n}, {first},
  {last}, {label}, {bookmark}, {date}), in the dialog and as
  `--split-names`.
- Combine files: a blank page after a file of an odd number of pages, the
  file's name at the foot of each page, every page as wide as the first,
  and the form fields of each file kept apart.
- Pages > Initial view: also the panel shown (bookmarks, thumbnails, layers,
  attachments, full screen), the document's title in the window bar, the
  window fitted to the page, right to left, and the bookmarks open to a
  level (`py-pdftools view --panel`, `--doc-title`, `--fit-window`,
  `--direction`, `--open-bookmarks`).
- Tools > Words looked up: each word looked up on the web from the
  selection is kept with its sentence, document and page, to review; a
  double click opens it there; delete, export as CSV or as flash cards for
  Anki.
- Tools > Pictures and their resolution: a double click goes to the
  picture again (it did nothing).

## 1.31.0 — 2026-11-29

- The bookmarks as a text file: Save the bookmarks as text and Bookmarks
  from a text file (the Bookmarks panel's right click), and
  `py-pdftools bookmarks show` and `set`. One per line, the title, | and the
  page as the book prints it (or @N), two spaces of indent for each level:
  a long outline is typed quickly in an editor.
- OCR again: scans that already carry a poor text of an earlier OCR (only
  invisible text) can be read again, their old text taken out first
  (Also read again… in the OCR panel, `py-pdftools ocr --again`). Pages
  with visible text are never read.
- Your own comments: written once in Settings > Annotations (My comments),
  the right click on a page puts one there as a note (Add a comment here).
- A contents page made of the bookmarks, put first: indented, with dot
  leaders and the page labels, each line a link to its place (Make a
  contents page from them… in the Bookmarks panel,
  `py-pdftools bookmarks contents`).
- Clear the list, a button beside the recent documents of a window
  without a document (as at the end of File ▸ Open recent).
- Help > What's new: the changes of the latest versions, in the language of
  the interface.

## 1.30.0 — 2026-11-29

- Fixed: the text that OCR writes into a document lost every letter
  outside Latin-1. Greek, Cyrillic, Hebrew or Arabic read well by Tesseract
  was saved as dots, so it could not be found or copied. It is now written
  with the glyphless font of OCRmyPDF, which covers all of Unicode's basic
  plane. On pages turned a quarter, the words now have their true length.
- The left panel can be closed by dragging its border to the edge of the
  window. Closed, the border stays there, wider, with an arrow: a click on
  it, dragging it back, a double click or F7 opens the panel again at the
  width it had. Open, the border is marked with dots.
- Faster: reading documents with thousands of annotations (about 40 %),
  comparing documents (about three times) and finding the ink of a page
  (Auto-crop, fit to the content).
- The Linux, macOS and Windows installers take a library's previous version
  when its newest has no ready-made package. In 1.29.1 the Windows install
  failed because lxml 6.2.1 came out without one, on Python 3.14 as on
  3.15; Python 3.15 was not the cause, as the notes of 1.29.1 said.

## 1.29.1 — 2026-11-29

- The installers for Windows, Linux and macOS use Python 3.14 when it is
  there, and a newer one only without it: with Python 3.15, installing
  failed on Windows, since a library py-pdftools needs (lxml) has no
  package for it yet.
- A test fixed for macOS.

## 1.29.0 — 2026-11-29

- File > Revert (F5): the document as it was last saved, after asking if
  there are changes. The Bookmarks panel moved to F12.
- Full screen (F11) starts at the page in view; Shift+F11 starts a
  presentation from the first page.
- View > Page layout: three, four or six pages side by side
  (Ctrl+Shift+3, 4, 6), and Outline the links and Outline the pictures.
- A formula (LaTeX) as a stamp, with a preview (needs LuaLaTeX or
  pdflatex).
- The text of a page is read by columns, so selecting, copying and the
  caret go one column after the other (Settings > Documents > Order of the
  text).
- File > Open the folder it is in (also in a tab's right-click menu).
- The field where a note is written has the note's colour, with black or
  white text, whichever reads better.
- Open with, on every system, for all that py-pdftools opens: e-books,
  Markdown, Word and the other documents it converts.
- Faster: the start and the opening of large documents, scrolling (no
  more stutters on pages with large pictures), and the reading of
  documents with thousands of annotations.
- A page that takes too long to draw can no longer stop the others from
  being drawn, nor make closing wait.
- Read aloud and Help > Reset all settings were removed (Settings > Reset
  to defaults remains).

## 1.28.1 — 2026-11-29

- Copying a table no longer makes the program crash as it closes, on some
  systems (the RPM's tests failed there, so 1.28.0 had no RPM on Copr).
- On Windows, an editor command for SyncTeX with a quoted part works.
- Tests fixed for Windows and macOS.

## 1.28.0 — 2026-11-29

- File > Export > Tables writes the tables of the pages (with or without
  rules) as Markdown or CSV; the tool Picture of an area copies the table
  in it (`py-pdftools export tables`).
- OCR: a list of your own words (Settings > OCR > My words), never
  doubtful; blank pages skipped; a page straightened, cleaned of specks or
  made black and white before it is read; and an area read again, in
  another language, with the tool Picture of an area.
- Snapshots: an area kept in sight in a small window of its own, which
  comes back with the document.
- Misspelt words are underlined in notes, comments and text boxes, with
  suggestions (with enchant; Settings > Annotations).
- A window with no document shows the recent ones, with their first pages.
- SyncTeX: Ctrl+Shift+click on a PDF made by LaTeX opens the source at
  that line; `py-pdftools-gui --synctex-forward` goes the other way.
- File > Save a copy > Reduced file size > Text scans in black and white:
  scans of text in one bit (CCITT G4), often five or ten times smaller.
- Tools > Inspect the file shows the objects of the PDF as a tree, with the
  data of their streams, and statistics (`py-pdftools audit`).
- New PDF from images can straighten photographs of pages (their corners
  found, or set by hand).
- Tools > Check the accessibility: rule by rule, with quick fixes and an
  HTML report (`py-pdftools accessibility`).
- Ask about the selection: explain, translate or summarise it with a
  language model on your computer (Ollama, LM Studio); off at first.
- The tool Select objects (Shift+V) moves, resizes, deletes and recolours
  the page's own text blocks, pictures and drawings, with a full
  right-click menu.
- Pages > Clean scanned pages: straightened, cropped to the text, spreads
  split at the gutter, without re-encoding; the background can be made
  even (`py-pdftools clean-scans`).
- Caret navigation (View > Go to, Shift+F7): move through the text and
  select it with the keyboard, also with vim's keys.
- File > New > New PDF from a scanner, with SANE's scanimage (optional).
- Tables and tests work with Fedora's older PyMuPDF too.

## 1.27.1 — 2026-11-29

- Every page of Settings has Help: a page of the web browser that explains
  each setting, with what it is at first, in English or Spanish as the
  interface is.
- Two tests fixed for running all in one process, as the continuous
  integration does (the program itself is unchanged).

## 1.27.0 — 2026-11-29

- Pages > Another PDF over or under puts the pages of another PDF under
  these (a letterhead: its first page on the first, its second on the
  others; a background) or over them (a stamp, a form), as a step that
  Undo takes back.
- Pages > Crop the pages crops them in the file: each page to its content,
  all to one box around their content, by margins, or to an area framed
  with the tool Picture of an area; or the whole pages again. What lies
  outside can be removed for good, not only hidden.
- With the pointer a moment over a link inside the document, or over a
  bookmark, a picture of where it goes shows beside it.
- View > Reading bar (Ctrl+Shift+B): a band over the line being read,
  moved with Down and Up, wider with Shift; it can dim the rest of the
  page. Next panel and Previous panel are now in View > Panels.
- The thumbnails frame the part of their page in view.
- Reading colours: Dark, keeping the colours (highlights stay yellow), and
  Leave the pictures in their colours.
- Compare visually first pairs the pages by what they have, so that a page
  added or taken out does not make every later page differ.
- EPUB, MOBI, FB2, CBZ and XPS open, made a PDF first (and DjVu, with
  DjVuLibre's ddjvu).
- The text exported reads the columns of a page one after the other, and
  Markdown keeps what is struck out struck out.
- Steady the stroke: a calmer line for freehand drawing, with the mouse or
  a pen.
- A document the program makes or comes to (the PDF of a book, a
  searchable or signed copy, a PDF a link leads to) opens in a new tab;
  the one open stays.
- Settings: the pen's settings are on the page Annotations; each page has
  Reset this page, and Settings > Reset to defaults puts every setting back
  as it was at first.
- Settings > OCR holds everything of OCR: the languages, turning the
  pages, the doubtful words, and, new, the resolution the pages are read
  at, how tesseract cuts the page into lines, and how many pages are read
  at once. The panel of the mode OCR and the searchable copies start from
  them.
- System check is in the menu Help only.
- Document properties scroll when they do not fit.
- The tool Link is only in Edit > Links (and on its toolbar), and
  Searchable (OCR) only in the menu OCR.

## 1.26.0 — 2026-11-28

- Moving through a document: Down a screen and Up a screen (Shift+Page
  Down, Shift+Page Up) keep the last lines in sight (how much: Settings >
  Documents); Halfway on and Halfway back (Ctrl+J, Ctrl+K) find a page by
  halving; Mark this place (Ctrl+M) and Go to the mark (Ctrl+Alt+M), one
  place in each document, kept between sessions; Follow a link by its
  letters (Ctrl+Shift+K).
- Each document reopens with its pages laid out as it was left (continuous
  or one at a time, two side by side, trimmed, the view turned).
- Find and highlight finds only in the chapter shown (its bookmark of the
  first level), and words near one another, in any order.
- The menu of the text selected looks it up on the web (Wikipedia,
  Wiktionary, Logeion, Perseus, DLE, WorldCat, Google Books; the list in
  Settings > Documents), and a small toolbar beside the selection
  highlights, underlines, strikes out or copies it with one click.
- The tool Picture of an area (Shift+X) copies or saves a framed area as a
  picture, with its annotations, or copies its text; the right click
  copies or saves the picture under the pointer and copies a link's
  address.
- View > Panels > Layers shows or hides the layers of the pages, in the
  view only.
- File > Save a copy > In grey or CMYK, and With text as outlines (no
  fonts needed).
- Tools > Check the file finds a damaged file (and the status bar says so
  when one opens) and saves a repaired copy.
- Previous view, Next view and reopening a document no longer land a little
  higher each time.

## 1.25.0 — 2026-11-28

- File > Save a copy > Linearized (fast web view) writes the document with
  its first page first, so that a browser shows it before the whole file
  has been downloaded; its version and protection are kept. From the
  command line: `py-pdftools pdf-version FILE --linearize -o OUT` (also
  with `--set`), and `py-pdftools pdf-version FILE` says which files are
  linearized.
- `py-pdftools pdf-version` says that a file is not found, instead of
  saying that it cannot be read as a PDF.

## 1.24.0 — 2026-11-27

- The pages can be drawn by another engine (Settings > Performance > Draw
  the pages with): MuPDF, as always, PDFium (the engine of Chrome: Fedora's
  Qt PDF, or pypdfium2 in the AppImage and the installers) or Poppler
  (through its pdftoppm). Only how the pages look changes: annotating,
  finding, saving and printing stay the same. As Okular does, the program
  can also ask which engine when a document is opened (off at first).
- Faster start: the first page of a document comes about a fifth sooner.
  It no longer waits the pause that gathers scrolls and zooms; the panel of
  the mode OCR is made the first time the mode is entered; the toolbars
  find their actions once; and the filter that hides the tooltips comes
  half a second later.
- The lists of third-party software credit the projects py-pdftools learnt
  from (Okular, Skim, PDFCraft, calibre, Visual Studio Code, KDE Plasma),
  and the programs Pandoc uses.

## 1.23.0 — 2026-11-27

- Settings > Annotations, a new page of the Settings dialog, holds the
  settings of the separate file of annotations: this document's
  annotations in a separate file (was File > Annotations in a separate
  file; applied with OK or Apply, and saved at once), those of new
  documents and hiding the files (both were on the page Documents).
- Export the annotations for Skim (File > Export > Annotations > For Skim
  (.skim)…): a `.skim` file with the name of the PDF, which Skim offers to
  read when it opens the PDF. The kinds Skim lacks go as the nearest
  (squiggly underline as underline, area highlight as a filled rectangle,
  polygons and freehand highlights as drawings, callouts as text boxes);
  insert-text marks, stamps and attached files are left out, and counted.
- With Pandoc, which is optional: the annotations report and the critical
  apparatus as Word, ODT, EPUB, HTML or LaTeX documents (File > Export >
  Annotations); the text of the pages, with its headings, lists and
  pictures, as such a document (File > Export > Text as a document); and a
  PDF made from a document in Markdown, Word, ODT, HTML, EPUB, LaTeX and
  the other formats Pandoc reads (File > New > New PDF from a document),
  with LuaLaTeX, XeLaTeX or Typst, in a font with Greek when one is
  installed. Without Pandoc these entries are turned off; Help > System
  check says what to install.

## 1.22.1 — 2026-11-27

- Fixed: Escape in the tags or in a reply of the panel Annotations went to
  Edit > Deselect all in an active window, and what was typed there was
  lost; it is kept now (the tags), or added (the reply). The tests of 1.22.0
  failed on it when its RPM was built, so 1.22.0 was published on GitHub
  and Codeberg only: its changes, below, come to Fedora (Copr), Debian and
  Ubuntu (APT) and Zenodo with this version.

## 1.22.0 — 2026-11-27

- Flatten annotations (Annotate > Flatten annotations…, Flatten… in the
  right-click menu of those selected, and File > Save a copy > With
  annotations flattened…): all of them, those selected or those of some
  kinds, in the document itself (Undo takes it back) or in a copy. Their
  comments, with their replies, can be written on the page, each in a small
  box level with its annotation, in the margin beside the text. The
  annotations not flattened stay exactly as they were.
- Copy to a new PDF… and Move to a new PDF…, for the pages chosen in the
  thumbnails (their right-click menu and the menu Pages): the new PDF opens
  in a tab; moving then deletes the pages from the document (Undo brings
  them back).
- Escape while writing a note, a text box, a callout or with the
  typewriter keeps what was written and goes back to the tool Select (it
  threw the text away); with nothing being written, it clears the selection
  first, then leaves the tool. In the panel Annotations, Escape keeps the
  comment and the tags, and adds a reply typed.
- The separate files of annotations are hidden in the file manager
  (.book.pdf.pdfnotes, and marked hidden on Windows); Settings >
  Documents > Hide the separate files of annotations turns it off.
- The questions asked when the annotations go into a separate file, or
  when the PDF must be saved with them, say plainly what happens and what
  each answer means.
- The properties of an annotation: its text five lines high, with a scroll
  bar, and the categories four rows; the dialog is shorter.
- The right-click menu of the pages no longer repeats, under More page
  actions, what it has already.
- Fixed: on Windows, saving the separate file of annotations could fail
  while another program held it a moment.

## 1.21.0 — 2026-11-26

- The annotations of a document can be kept out of the PDF, in a file of
  their own beside it: for book.pdf, book.pdf.pdfnotes (XML). The PDF then
  stays exactly as it was. File > Annotations in a separate file switches a
  document either way and saves at once; going apart, it asks whether to
  leave the PDF's own annotations in it or take them out. Nothing is lost
  either way: the annotations that came from the PDF are edited too, and
  going back they are changed where they are; those taken out are kept as
  an exact copy of their objects, and put back as they were, with the keys
  and looks of other programs.
- Settings > Documents > Save the annotations: in the PDF itself (as
  before) or in a separate file, for documents that have none yet.
- File > Save a copy > With the annotations in the PDF, for a document
  that keeps them apart.
- If another program changes the PDF, the annotations kept apart still find
  their place: those it added are shown too, and those on a page it turned
  are turned with it. A save of the separate file from another computer
  (through Dropbox, say) opens the document again.
- File > Import annotations > From Skim's notes (.skim): the notes of Skim,
  the PDF reader of the Mac, in both its forms.
- Importing from another copy of the PDF also reads that copy's separate
  file, if it has one.
- The RPM runs its tests in parallel: it is built in about a minute.

## 1.20.0 — 2026-11-26

- Fixed: a quick move of the eraser left untouched what it crossed between
  two positions of the mouse; it erases along the whole way now.
- With the pages drawn by the graphics card, highlights, areas and the
  marker are drawn see-through instead of multiplied, which OpenGL's
  painter cannot do: it printed "Unsupported composition mode" for each.
- The messages of KDE's libraries (`kf.*`, from Plasma's file dialog)
  no longer fill the terminal; `QT_LOGGING_RULES` still overrides this.
- Fixed: saving, a change of the document itself that leaves its pages as
  they were (page labels, in Foliate), and undoing or redoing one, moved
  the view to the top of the page shown; it now stays exactly where it was.
- The Annotations panel no longer opens by itself with the mode Annotate;
  F4 shows it. Settings > Appearance > Show the Annotations panel when the
  mode Annotate is chosen (off at first) brings back the old way.
- File > Open recent opens the document in a new tab beside the one
  shown, instead of replacing it; in a window without a document it opens
  there, and a document already open is only brought to the front.
- File > Export has Text (Markdown)… and Text (plain, UTF-8)…, each
  dialog starting with its own type (HTML is still in both), and File >
  Export > Annotations has As a report (plain text, UTF-8)…, the report
  without the marks of Markdown (headings underlined, the marked text in
  quotation marks).
- Quitting with more than one document open, or closing a window of tabs
  that has several, asks first. Settings > General > Warn before closing
  several documents at once (on at first) turns it off, and so does
  unticking "Warn me again next time" in the question.
- The installer for Windows can be signed with Authenticode by SignPath
  (free code signing for open-source projects, with SignPath Foundation's
  certificate), from `.github/workflows/installers.yml` at each release tag,
  once the project is accepted there; `CODE_SIGNING_POLICY.md` is its
  policy, and the installer now says its product name and version.
- Fixed: with "Draw the pages with the graphics card (OpenGL)" on
  (Settings > Performance), the text of the pages looked blurred at every
  zoom. The page often falls between two pixels of the screen, and OpenGL
  smoothed its picture there; a page shown at its own size is now drawn on
  whole pixels, as sharp as without the graphics card.
- The processes that draw the pages start with the program, while its
  window is built, so the first page comes about a tenth of a second
  sooner; one that dies with a page is replaced at once.
- The thumbnails are drawn at a lower priority than the pages in view and
  the window, which get the processor first when the computer is busy.
- Fixed: after a change of the document itself (labels, pages turned or
  moved, OCR, links, bookmarks...), the view could jump to another page,
  from the 40th to the 19th: the list of thumbnails, made again, was taken
  for a click on one of them.
- After a change of the document itself, undoing it, or saving, the pages
  and thumbnails the change did not touch are shown at once as they were
  drawn, wherever they went, instead of being drawn again; only the pages
  changed are. On a scanned dictionary the pages in view came back after
  about 0.1 s instead of 0.5 to 0.8.
- The words of a page in view are read by the process that draws it, the
  first time, and come with it: selecting text, the tool cursor over text
  and the links in the text no longer stop the window for a moment on a
  dense page (5 to 15 ms, sometimes 90). Those of a page are read once
  for all uses, not twice.
- Settings > Performance > Keep the thumbnails on disk (off at first): a
  scanned document opened again shows its thumbnails at once (in a test,
  0.1 s instead of 0.4). They are kept by what each page draws, at most
  200 MB, and all removed when a redacted copy is written or the setting
  is turned off.
- The pages kept drawn are limited by the memory they take (64, 256 or
  768 MB, by the memory setting), not by their number: at a low zoom more
  are kept, and at a high one sixteen large pages no longer take a
  gigabyte.
- `tools/release.py` now publishes each release on Zenodo
  (`tools/zenodo.py upload --publish`), instead of leaving a draft;
  `--zenodo-draft` still leaves one. `tools/zenodo.py publish` publishes a
  draft already there (by default the one waiting with the project's title).

## 1.19.0 — 2026-11-25

- View > Theme and View > Icons, also in Settings > Appearance, change
  at once in every window: four more colour themes (Nord, Solarized light
  and dark, Sepia), and the icons of the desktop's theme, the program's
  own everywhere, or any icon theme installed. The program's own icons
  are drawn with light lines on a dark interface (Signature's was
  unreadable there). On Windows and macOS the program's themes use Qt's
  Fusion style, whose colours they control; a theme is set again if the
  desktop changes the colours while the program runs. The light theme's
  selection is a little darker, for contrast.
- View > Read aloud (F12) reads the text with the system's voice, from
  the page in view on, a sentence at a time, the sentence highlighted
  (and the word, where the voice tells it); Shift+F12 pauses, and the
  speed is kept. It needs Qt's QtTextToSpeech: in the PySide6 of the
  distributions, or `pip install 'py-pdftools[speech]'`.
- The tooltip of each toolbar button shows the tool's name and key
  again: they were lost after the first click.
- Note: dragging a box gives the note's pop-up window that place and
  size; the icon stays where the drag began. While the button is held,
  Note and Attach file show a frame where the icon goes, and the tools
  that drag a box show a frame of dashes while dragging.
- The picture in a digital signature is larger, and its size is chosen
  in the dialog to sign.
- Every search finds quotes as typed or as printed: `"` finds curly and
  angle quotes, and `don't` finds `don’t`.
- Run steps on several files has the step Pages as pictures.
- An attached file that would run instead of opening (`.exe`, `.js`,
  `.sh`, `.app`…) is not opened; it can be saved. A link to such a file is
  refused too.
- An error the program did not expect shows a dialog with its details,
  which a button copies for a report.
- A presentation keeps the screen on.
- Fixed: Close document (Ctrl+W) asked about unsaved changes after the
  document had already left the screen; it asks first now.
- Fixed: the line of a strikeout was drawn some points too high on the
  screen; it is where the saved file has it.
- Fixed: in Impose, Save (or Apply) pressed less than a second after
  changing an option could be lost: the automatic preview due then took
  the place of the run the save waited for.
- The window is brought back onto a screen if it was left on one that
  is gone, or is larger than this one. The copies of opened attachments
  are deleted two days later. A redacted copy leaves the pages without
  redactions exactly as they were.

## 1.18.1 — 2026-11-25

- Fixed: on Windows, and on Linux without a desktop's settings, Quit had
  lost Ctrl+Q in 1.18.0 (Qt gives no standard key for it there): Ctrl+Q
  and Ctrl+W are now named explicitly, besides the platform's keys. 1.18.0
  reached only GitHub and Codeberg; its RPM did not build.

## 1.18.0 — 2026-11-25

- Ctrl+W is now File > Close document: it closes this document only, its
  tab or its window, and the program stays open; after the last document
  an empty window is left (it was Close window, which ended the program
  with the last window). Alt+F4 now also quits, as Ctrl+Q does.
- Fixed: File > Save a copy > Reduced file size (and `py-pdftools
  reduce`) could turn a white shape black, such as the box behind a logo
  in a letterhead. MuPDF's function for redrawing pictures passed every
  page through a filter that lost a fill colour given without a colour
  space (legal in PDF). The pictures are now redrawn by py-pdftools
  itself, object by object, and the content of the pages is never
  rewritten: only compressed again, byte for byte. Pictures in black and
  white (one bit) are left as they are. Pages as pictures no longer
  rewrites the content of the pages it leaves either.
- Help > Reset all settings: after asking, every window closes (each asks
  about its unsaved changes), `config.toml` is moved aside as a dated copy
  (`config-YYYY-MM-DD-HHMMSS.toml`, beside it) and the program ends, to
  start again with the usual values. Stamps, signatures, digital IDs,
  trusted certificates, recipes and profiles are not touched.

## 1.17.0 — 2026-11-25

- The part Textual criticism of an annotation's properties is folded: one
  line shows the entry as in an apparatus (`Conjecture: lemma ] reading
  A`), and an arrow unfolds its fields. Ticking the part unfolds them. The
  dialog is about 250 pixels lower.
- File > Save a copy > With pages as pictures: a copy in which the pages
  chosen (all, or a list such as `2-5, 9, last`) are pictures of
  themselves, at the resolution chosen (300 dpi by default), PNG or JPEG,
  in colour or grey. They look the same, but their text, fonts,
  annotations and form fields are gone from them (the last two drawn into
  the picture). Bookmarks, labels, links, the other pages and the
  protection stay. The copy opens in a new tab. On the command line:
  `py-pdftools rasterize FILE -o OUT [--pages] [--dpi] [--format]
  [--quality] [--gray]`.
- `tools/zenodo.py`: the description of the deposit is now the whole
  README of the tag, in HTML. The draft also gets the contributor (the
  project leader), the languages, the copyright, the repository on GitHub,
  the programming language and the development status, these last through
  Zenodo's records API (its deposit API does not take them). The token can
  be kept in the desktop keyring (`secret-tool store --label="Zenodo
  token" service zenodo`) instead of `$ZENODO_TOKEN`; `tools/zenodo.py
  check-token` says whether there is one.
- `tools/zenodo.py` prepares the deposit of a release for Zenodo. `collect`
  puts in `dist/zenodo/` the tree of the tag as
  `py-pdftools-VERSION-source.tar.gz`, with its signature, a signed
  `SHA256SUMS` of the deposit and the public key, and checks every signature
  with only that key (`--packages` adds the files of the release). `upload`
  sends it to Zenodo as a draft, a new version of the deposit if there is
  one already, and never publishes it. `tools/release.py` now collects the
  deposit after the tag and uploads it as a draft, unless `--no-zenodo`. The
  metadata are in `.zenodo.json`.

## 1.16.0 — 2026-11-25

- **Installers for Windows and macOS that need nothing else**:
  `py-pdftools-VERSION-windows-x64-setup.exe` (Windows 10 and later) and
  `py-pdftools-VERSION-macos-arm64.dmg` (macOS 15 and later, on Apple
  Silicon), each with its own Python, Qt and libraries, pyHanko among them.
  The one for Windows installs for the user or for everyone, with a
  Start-menu entry and py-pdftools in "Open with" for PDFs; on macOS the
  Finder offers it for PDFs. There is none for Intel Macs: PyMuPDF and
  pikepdf no longer publish their libraries for them. They are signed, with
  their checksums in `SHA256SUMS-installers`.
- **The menu Annotate in submenus**, grouped as the toolbars are
  (Selection, Text markup, Notes and text, Shapes, Drawing); every tool
  keeps its key.
- **A sign for comments**: a highlight, a box, a line or a drawing with a
  comment has a small speech balloon in its colour beside its top right
  corner; pointing at it shows the comment.
- **Annotations readable on scanned pages**: on a page much larger than
  paper (a scan put in the PDF at one point to the pixel measures over a
  metre), new annotations are made larger in proportion: their text, their
  lines, a text box, a callout, a check mark, a stamp, a signature. The
  field where a note is written is never smaller on the screen than at
  100 %.
- **Note icons of one size**: the icons of notes and attachments are 16
  pixels on the screen at every zoom, and are saved with the flags of PDF
  that ask other readers to do the same.
- **Pages with a unit of their own** (`/UserUnit`, in some PDFs of large
  format): the text and the lines of their annotations are of the size
  asked; they came out several times larger.
- The options in the user manuals have their two hyphens (`--uninstall`
  was printed with a dash).

## 1.15.0 — 2026-11-24

- **Every search as quick as Find as you type**: Find and highlight, Find
  all and Find as you type read each page once, into one index of the
  document that they share. Find all on a thousand pages took nearly half a
  minute; now under two seconds the first time, and a tenth of a second
  after. The places found are the same as before.
- **Find all does not freeze the window**: the places come into the list as
  they are found (the first ones at once), a new search or the panel closed
  stops the one running, and the pages are read ahead while the panel is
  open.
- **The mode OCR opens at once**: finding the scanned pages no longer reads
  the text of every page (a book of text: a twentieth of a second instead
  of almost half).
- **`py-pdftools-gui --no-tray`**: a program of its own that time, whatever
  Keep running in the background says (to try a version from the source
  beside the one installed).
- The manuals show My signatures in a picture.

## 1.14.0 — 2026-11-24

- **Signing digitally, said plainly** (File > Security > Sign digitally): in
  three steps. Your digital ID: without one, the dialog says what it is and
  offers to create it there; with one, whose it is and until when, and its
  password checked as it is typed. Where the signature appears, in words.
  Why you sign. The rest under More options. The dialog to create an ID
  marks what is optional and says what its two files are for.
- **Handwritten signatures from a picture**: My signature (right click on
  the Signature tool) takes a scan or a photo of a signature; the paper is
  made transparent, measured in each picture (grey or bluish paper of a
  photo taken indoors too), a picture already transparent is taken as it
  looks on a page, and it is cut to the signature.
- **My signatures**: several kept (a whole signature, initials…), each
  drawn or from a picture, with its own width; the Signature tool puts the
  one chosen, and its right click lists them.
- The signature's **size**: a box dragged with the Signature tool sets its
  width (a frame of dashes shows it while dragging), and each signature has
  its width in centimetres for a click.
- **A visible digital signature can show the handwritten signature**, with
  the name, the time and the reason small under it.
- Help > Find a command has **Ctrl+Shift+P**, as in VS Code (Ctrl+Alt+I
  still works); View > Full screen keeps F11.

## 1.13.0 — 2026-11-23

- **A menu Find**, after Edit, in every mode, with every search: Find as
  you type with its next and previous place, Find and highlight (Find and
  redact in Redact) and Find all.
- **Find as you type comes down from the top**: a small panel over the top
  right corner of the pages that slides down when called and up when
  closed, with Aa (capitals), á (accents), All, the place shown, the arrows
  and a menu. **Ctrl+F** and **/** bring it down, F3 and Shift+F3 go
  through its places, and Find and highlight has **Ctrl+Shift+F**. The
  status bar stays. The quick find box is gone: the panel does what it did.
- **The toolbars by kinds of work**: File, Edit, Mouse tools (Select text,
  Hand, Zoom to area, Magnifier), Navigation (Back, Forward), Page
  navigation, Zoom, Find (the dialog and the panel) and Tools (Page sorter
  and Word index). The arrangements kept are put in the new order once; the
  panels stay where they were.
- **Settings > Toolbars > Reset the toolbars** (also in the right click on
  a toolbar): every toolbar as it was at first, in every mode, after asking.
- **Apply** in Settings, as in KDE Plasma: the changes in effect at once,
  the window left open.
- The tests run at once, each file in a process of its own
  (`uv run python tools/test.py`): some twenty seconds instead of over a
  minute.

## 1.12.1 — 2026-11-23

- Find as you type is alone in the last row of the window: while it is
  open, the status bar is hidden and its messages are shown at the right
  end of the bar.
- It is instantaneous: a search goes forward from the page shown and stops
  at the first place found, shown at once; Next and Previous search on from
  there. The other places are counted afterwards, a little at a time while
  the program is idle; meanwhile the bar says the page of the place shown.
  A text that is not in the document still reads every page not read yet,
  and the bar says how far it has got.

## 1.12.0 — 2026-11-23

- **Find as you type** (Edit, Alt+Shift+F): a toolbar at the bottom of the
  window that searches the whole document at every letter typed, goes to
  the first place from the page shown and highlights every place found.
  Next and Previous (Enter, Shift+Enter, or F3, Shift+F3 while it is open),
  All, As you type, Match case and Match accents; the box keeps the last
  texts searched and turns reddish when nothing is found; two buttons take
  the text to Find and highlight (or Find and redact) and to Search
  results. The other searches are as they were.
- It is fast: it searches an index of the text read ahead while the bar is
  open, so a search in a thousand dense pages takes a few milliseconds.

## 1.11.0 — 2026-11-23

- **Tools menu**, in every mode, between View and Settings: what works on
  the document as a whole or on several (Page sorter, Word index, Run
  steps on several files, Compare, Find all). The mode Annotate's own menu,
  called Tools before, is now called Annotate.
- **Page sorter** (Tools, Ctrl+Alt+G): every page in a grid of large
  thumbnails, to put a long document in order by dragging its pages,
  several at once, and turn, duplicate or delete them; OK makes it all one
  step of the history, with the labels following their pages.
- **Run steps on several files** (Tools): some of OCR, a header or footer,
  a watermark, a reduced file size and PDF/A, in the order chosen, on each
  file of a list; the results go to a folder, never over another file, and
  a file that fails does not stop the others. The steps can be kept as
  named recipes.
- **History** (View > Panels, F10): every step of undo since the document
  was opened, each said in a few words; a click on a step undoes or redoes
  everything up to it.
- **Stamps of one's own** (right click on the Stamp tool > My stamps): made
  of a picture or of a page of a PDF (only what is drawn on it, on a
  transparent background, at its true size), kept in a library and put
  like the standard ones.

## 1.10.1 — 2026-11-23

- The test of the attached files passes on Windows: it compared the file
  opened as text, and Qt writes the path C:/... where Python writes C:\...
  (the program itself was right).

## 1.10.0 — 2026-11-23

- **Attached files** (View > Panels, F9): the files the document carries,
  attached to it or to its pages, with their size and description; a double
  click opens one, and they can be saved (several into a folder), added to
  the document or removed, which is undone like any other change.
- The tests of signing make their gpg folders under /tmp: on macOS the path
  of gpg's socket in pytest's folders was too long, and no key was made.

## 1.9.0 — 2026-11-23

- **Okular's keys**, where they do the same thing: F7 shows or hides the
  thumbnails (F3 before); F3 and Shift+F3 go to the next and the previous
  place of the quick find; / puts the cursor in the quick find; Ctrl+Shift+P
  starts the presentation (as F11 does), and B in it makes the screen black
  until another key is pressed.
- **Bookmarks**: Ctrl+B adds one at the place shown, and View > Go to has
  the next and the previous bookmark.
- **Tabs**: File > Reopen closed tab (Ctrl+Shift+T) opens the last tab
  closed again, at its page; Alt+Shift+1 to Alt+Shift+9 go to a tab (9, the
  last).
- **Copy text without line breaks** (Ctrl+Shift+C): the text selected as one
  paragraph, with the words cut by a hyphen at the end of a line joined
  again.
- **The Magnifier** (Shift+Z): while the mouse button is held on a page, a
  lens shows that part of it three times nearer, drawn again sharp.
- **Trim margins** (View > Page layout): only the inked part of each page,
  so that the text is larger in the same room.
- **Search results** (View > Panels, F8): every place of a text in a list,
  with its page and the words around it; a click goes to each.
- **Find a command** (Help, Ctrl+Alt+I): any command of the menus, found by
  any word of its name or of its place in them, and run.
- **Compare visually** (File > Compare): this document and another PDF page
  by page, side by side with what looks different framed, or one over the
  other (this one red, the other blue); next and previous page that
  differs.
- **Accessibility**: every field and list has a name for screen readers;
  View > Next panel (Ctrl+F6) and Previous panel (Ctrl+Shift+F6) take the
  keyboard from part to part of the window; Settings > Appearance > Theme
  has High contrast.
- On macOS, the release's own check of its signatures finds gpg (the tests
  of signing failed on GitHub's macOS runner since 1.8.17).

## 1.8.18 — 2026-11-23

- **Toolbars that stay together**: when a toolbar is let go, the toolbars of
  its row go side by side again, from the start of the row and in their
  order, without the empty space a drag used to leave between them; each
  stays in its row. To have an empty space where one is wanted, Customize
  the toolbars has **Add a spacer**, beside Add a separator: an empty space
  that stretches, as in KDE's toolbars (at the end of a row it pushes what
  follows to the edge of the window).
- The **handles** of the toolbars, by which they are dragged, are wider (14
  pixels; Fusion's were 9).

## 1.8.17 — 2026-11-22

- **Every release signed**: besides the RPM, each file published (the
  wheel, the source, the ZIP, the AppImage, the Debian package) comes with
  its signature (`.asc`), with `SHA256SUMS` and its signature, and with the
  public key; the tag of the version is signed too. Each signature is
  checked with the published key before anything is published. The README
  says how to check a download.

## 1.8.16 — 2026-11-22

- **Zoom up to 10000 %** (it stopped at 1600 %), typed in the box of the
  zoom or chosen there (3200, 6400 and 10000 % are offered), and with
  Ctrl++ or the wheel: only the part in view is drawn, in tiles.
- **A list of OCR languages to download**: in OCR > Languages, each language
  has a box; those ticked make a list, shown under the table, which
  Download takes one after another. One that cannot be downloaded does not
  stop the others, and is said at the end.

## 1.8.15 — 2026-11-22

- **One configuration file**: what the window keeps of itself (its size,
  the arrangement of each mode, the toolbars, the recent documents and
  those open at the end) is now in `config.toml` too, after the settings,
  in the tables `[window]` and `[impose]`, no longer in a second file of
  Qt's (`py-pdftools.conf` on Linux, the registry on Windows, a `.plist` on
  macOS); the first start moves it there and removes the old file.
- **"The tabbar"** in place of "the bar of the tabs", in Settings > General
  and in the documentation.
- **Shorter, usual names** for about ninety menu items, panels, tools and
  settings, in English and in Spanish, after comparing them with those of
  PDFCraft: Fit page, Fit width, Two-page view, Page thumbnails, Document
  properties…, Check for updates…, Validate signatures…, Extract pages…,
  Insert pages from file…, Mark for redaction, Preview redactions, the
  panels Form fields and Redaction marks, Strikethrough, and others. The
  manuals and their pictures use the new names.

## 1.8.14 — 2026-11-22

- **The RPM on Copr**, which 1.8.13 did not reach: one test made Python
  crash when it ended, after all of them had passed (the program was not
  affected); the test is mended.
- **Windows**: Start with the session (Settings > General) is now a value in
  the key Run of the user's registry, so no console shows for a moment at
  login; the .cmd file that older versions put in the folder Startup is
  removed.
- **macOS**: the application made by the installer opens PDFs from the
  Finder (Open With), and a document opened from there, or dropped on its
  icon in the Dock, goes to the program already running; a click on the
  Dock with no window open (in the background) opens one; the icon in the
  menu bar is in black, as the others there.

## 1.8.13 — 2026-11-22

- **The toolbars, at first**: all in one row, Page navigation among them
  (between Navigation and Zoom, no longer at the bottom of the window);
  small icons (16), the bar of the modes too, whose buttons say the name,
  the key and what the mode is for in their tip; and File without Print,
  which stays in the menu File (Ctrl+P). A toolbar already moved or changed
  keeps its place and its buttons.
- **Toolbars and panels dragged out of a window in tabs** stayed on the
  screen, each with its icon in the taskbar, after the window was closed,
  and when another tab came to the front; they now hide with their tab, and
  come back with it.

## 1.8.12 — 2026-11-22

- **A quicker start**: the workspace of Impose is made the first time the
  mode is entered, not at every start; tesseract is looked for in another
  thread while the rest loads, and Ghostscript when the menu Save as opens.
  Without a document, the window shows in about 240 ms instead of 330.
- **Documents with many links open faster**: where each link goes is read
  from the link itself (PyMuPDF listed the annotations of the page again for
  every link); the manual, with 590 links, is read three times as fast.
  Links with addresses PyMuPDF does not take as web addresses, which showed
  nothing in the list of annotations, now show the address.

- **Help > Check for a new version** asks GitHub for the latest version
  (only then: never by itself, and sending nothing about the user) and, if
  there is a newer one, says how to install it for the way this copy was
  installed (RPM, `.deb`, AppImage, installers, source or pip), with a
  button to the page of the release.
- **The installer for Windows** took an option written as for install.sh,
  `--uninstall`, as the Python to use, and said that Python 3.14 was
  missing; it now takes `--uninstall`, `--desktop` and `--python` as well
  as `-Uninstall`, `-Desktop` and `-Python`, says that any other word is an
  unknown option, and that a Python given with `-Python` is not usable when
  it is not.

## 1.8.11 — 2026-11-22

- **Word index** is also a button on the toolbar Find, with an icon of its
  own (a list of terms with their pages, and a magnifier).

## 1.8.10 — 2026-11-22

- **Check the configuration** went unseen at the foot of Settings >
  General, under a long list; it is now a button on the row of OK and
  Cancel, seen from every tab, and an entry of the menu Help.
- **Settings > Colours** shows each colour as a patch of it, with its name
  in the tip, instead of its name and meaning, which repeated the field
  beside it.
- **pyHanko with the RPM**: installed with `pip install --user`, it was not
  found, since the RPM starts Python with `-s`, which leaves out the user's
  packages; the program now looks there for it (after the system's), and
  Check the configuration and the menu say how to install it for each kind
  of installation.
- **Animated zoom** with Ctrl and the wheel: the place under the pointer
  drifted a pixel or two at each turn, the roundings of the scroll bars
  adding up frame by frame; it is now fixed when the zoom starts and stays
  put (found by the tests on GitHub's macOS).

## 1.8.9 — 2026-11-22

- **Left and Right** turn the pages in the view of the pages: the previous
  and the next one (a pair, with two side by side), while the pages fit
  across the view; zoomed in wider, they scroll sideways as before, and
  with annotations selected they still move them.
- **Icons on Windows and macOS**: the light or dark variant of the icon
  theme was looked for without minding capitals, which their file systems
  ignore, so a name not quite right could be taken (found by the tests on
  GitHub's Windows).

## 1.8.8 — 2026-11-21

- **Long documents, faster**: fitting the zoom (at every resize of the
  window, and when a panel opens or closes) went through every row of pages
  once for each page; with 2,000 pages it took 300 ms, now 7, and turning on
  two pages side by side 96 ms instead of 690.
- **Scrolling long documents**: the page in view, and the pages to draw,
  were found by going through every page at each step of the scroll (3.3 ms
  with 2,000 pages, a fifth of the time of a frame); they are now found by
  bisection on the rows, in 0.01 ms.
- **Opening long documents**: laying out the pages asked MuPDF for the size
  of each page twice, and gave every page the items of its rendering even if
  it was never seen; with 2,000 pages, 31 ms instead of 133, and two pages
  side by side are turned on in 37 ms.
- **Animated zoom**: Zoom in and Zoom out, and Ctrl with the wheel, grow or
  shrink the pages in a few frames instead of jumping (with the wheel, the
  place under the pointer stays under it); the sharp picture comes when the
  zoom stops.
- **Smooth wheel**: a turn of the mouse wheel glides as far as it jumped,
  in a few frames; turns meanwhile add up, and a touchpad, which already
  scrolls by pixels, is left as it is. Both are turned off in Settings >
  Performance > Animate zooming and scrolling with the wheel.
- **Pages shown sooner**: each page drawn for the view was copied and then
  converted to the format of the screen; it is now converted once, as it
  arrives (1.3 ms instead of 3 for a page at 300 %). The thumbnails stay in
  the smaller format.
- **Colours of the interface** (Settings > Appearance): Light and Dark did
  nothing where the desktop's theme keeps its own colours (KDE, through its
  portal); they now set a whole palette of the program's own, the view
  behind the pages follows at once, and the icons take the light or dark
  variant of the desktop's icon theme where it is installed. System gives
  the desktop's colours and icons back.
- **The box of the page** was shown twice, on Page navigation and on the
  toolbar at the top, beside the zoom. It is now only on Page navigation
  (or wherever it is put in Customize the toolbars); the toolbar at the top,
  now Zoom box, has the zoom alone. The details of the page (its size and
  orientation) are the tip of the count, "of 180".
- **Windows**: writing over a file (saving, protecting with passwords,
  combining, PDF/A and PDF/X, form data) waits a moment, up to about two
  seconds, when another process holds the file briefly (the antivirus, or
  the processes that draw the pages reading it), instead of failing at once
  (found by the tests on GitHub, which failed now and then).

## 1.8.7 — 2026-11-21

- **Check the configuration** stopped with an error when an OCR language
  chosen in Settings was not installed, the very case it should report; it
  now says which ones are missing (found by the tests on GitHub, whose
  computers have only English).

## 1.8.6 — 2026-11-21

- **Thumbnails**: in the middle of their panel, however wide it is made,
  not on its left side.
- **Page labels**: a page is shown by its label, or by its number if it
  has none, never both: the thumbnails say "1", not "2  1", and the count
  beside the box of the page says only how many pages there are ("5", not
  "2/5"). Foliate's list of pages still shows both, as it is for setting
  the labels.
- **Check the configuration** (Settings > General): a list of what
  py-pdftools needs and whether it has it (Python and its libraries,
  pyHanko, tesseract and the OCR languages chosen, Ghostscript, the space
  of the temporary folder), whether the configuration file can be read and
  written, which of its values are not valid or known, and shortcuts used
  twice, each with what to do; the report can be copied as text.
- **Graphics card**: Settings > Performance > Draw the pages with the
  graphics card (OpenGL), off at first, from the next start, for smoother
  scrolling and zooming. Where OpenGL does not work, the pages are drawn as
  usual, and Check the configuration says why.
- **Impose**: F5 runs Preview again. It was also the key of the bookmarks
  panel, and with two actions on one key Qt ran neither; the bookmarks are
  put away while Impose is on (it shows no pages), and come back after.

## 1.8.5 — 2026-11-21

- **Bookmarks**: their panel is hidden by default. It opens only when asked
  for (View > Panels > Bookmarks, F5), not when a document asks for its
  bookmarks to be shown, nor from the arrangement kept from another
  session; once open, it stays in every mode until it is closed.
- **Tooltips**: those of the toolbars show always, even with Settings >
  Appearance > Show tooltips off, which now governs only the others; the
  items of the toolbars that had none (the count of pages, the fields of
  Impose's toolbar, Undo apply) have one.
- **Quick find**: a box on the toolbar Find (Ctrl+Shift+F puts the cursor
  in it) that finds a text without opening the dialog: Enter goes to the
  next place, from the page shown, Shift+Enter to the previous one, without
  minding capitals or accents; beside it, which place of how many. Esc goes
  back to the pages.
- **Page and zoom**: some room between the box of the page and the count
  of pages, which touched.

## 1.8.4 — 2026-11-21

- **Debian and Ubuntu**: each release now has a `.deb`
  (`py-pdftools_VERSION-1_amd64.deb`), for Debian 12, Ubuntu 22.04 and
  later, installed with `sudo apt install ./py-pdftools_*_amd64.deb`. It
  brings its own Python 3.14, Qt and libraries in `/opt/py-pdftools`, as
  the AppImage does, with the commands `py-pdftools` and
  `py-pdftools-gui`, a menu entry and the manual pages.

## 1.8.3 — 2026-11-21

- **Windows**: Protect with passwords failed, since it writes over the file
  the window had open, which Windows does not allow; the document is now
  closed first, and shown again if the protection fails. The processes that
  draw the pages read the document into memory there, so as not to keep its
  file open, which could make saving fail too.
- **Windows**: the CSV of the data of a form, and the table of many forms
  (`py-pdftools form table`), had an empty line after each row.
- The tests on GitHub pass again on Ubuntu and Windows: on Ubuntu they draw
  offscreen, and three tests now follow Windows' rules.

## 1.8.2 — 2026-11-21

- **Toolbars**: a change of their look (text beside or under the icons,
  icons only, text only, the size of the icons), of their lock or of their
  buttons now reaches every window and tab open, not only the one where it
  was made; the others went on showing the toolbars as they were, so the
  change seemed lost. It is also written to the disk at once.

## 1.8.1 — 2026-11-21

- **Recognise the text of these pages (OCR)**, in the right click on the
  thumbnails, works in every mode; it was grey everywhere but in the mode
  OCR.
- **Extract to a new PDF** opens the new file in a new tab beside the
  document.

## 1.8.0 — 2026-11-21

- **Word index** (from pdf-word-finder): Edit > Word index finds the words,
  phrases or regular expressions of a list and gives the pages where each
  appears, by their labels, as lines ready for the index of a book
  (`Sharahzad 3, 5, 23, 34`), or in detail, with how many times and the
  context; it copies the result, or saves it as text or CSV. From the
  command line: `py-pdftools find-words`, with pdf-word-finder's options.
- **The box of the page and the box of the zoom**, once fixed above the
  pages, are on a toolbar of their own, Page and zoom, which can be moved
  anywhere or hidden.
- **The bar of the tabs** is hidden while a window of tabs has only one
  document; Settings > General > Show the bar of the tabs with only one
  document open (off at first) shows it always. With the view split, it is
  always shown.
- **Settings** no longer squeezes its rows in a small window, where the
  texts under a field were covered by the next one: its tabs scroll.
- The field to name **another pdf2iso** is gone from Settings and from the
  settings of redaction: pdf2iso is part of py-pdftools.
- **Previous page and Next page** are only on the toolbar Page navigation,
  no longer also on Navigation.
- The user manuals carry the right version (1.7.0 shipped them saying 1.6).

## 1.7.0 — 2026-11-21

- **Page navigation**, a toolbar at the bottom of the window: First page,
  Previous page, the box of the page shown ("12 of 180", which takes a
  number or a label), Next page, Last page. It is edited like the others in
  Customize the toolbars, where its box can also go on any other toolbar.
- **File > PDF properties**: what the document is (title, author, dates,
  the programs that made it, PDF version, pages and page size, whether it
  is tagged, linearized, signed or encrypted, what it does not allow) and the
  fonts it uses, with their type, encoding, embedding and pages; Copy puts
  it all on the clipboard.
- **Sharper text**: after the gamma, an unsharp mask makes the edges of the
  letters steeper, light in Sharper and stronger in Sharpest; it shows most
  when the pages are zoomed out.
- **Fewer bubbles**: the hint of a mode is no longer shown when a mode is
  chosen, and the tooltips are off; Settings > Appearance turns either on
  (F1 still shows the hint).
- The user manuals have an index (about 600 entries in each language).

## 1.6.2 — 2026-11-21

- **The user manual**, in English and Spanish:
  [docs/MANUAL_en.pdf](docs/MANUAL_en.pdf) and
  [docs/MANUAL_es.pdf](docs/MANUAL_es.pdf), made with LaTeX from
  `docs/MANUAL_en.tex` and `docs/MANUAL_es.tex`. It explains how to install
  and start the program, the window, each mode, the work on whole files,
  the settings, the command line and the keys, with 34 pictures of the
  window and its dialogs in each language, which `tools/manual_images.py`
  makes again whenever the window changes.
- The READMEs said that the right click on a toolbar sets how that toolbar
  looks; since 1.6.0 it sets all of them.

## 1.6.1 — 2026-11-21

- **Sharper text on the pages**: Settings > Appearance > Text on the pages
  (As drawn, Sharper, Sharpest). MuPDF draws the edges of letters soft,
  not snapped to the screen's pixels as the desktop's fonts are; Sharper,
  the default, darkens those edges.
- docs/THIRD-PARTY.md (and TERCEROS_es.md): the open-source software
  py-pdftools uses, with its licences.

## 1.6.0 — 2026-11-21

- **A quicker start**: Settings > General > Start with the session puts
  py-pdftools in the desktop's autostart, in the tray and without a
  window (`py-pdftools-gui --background`); in the background a window is
  kept ready for the next document, which opens in about 20 ms instead of
  half a second.
- **Settings > Appearance**: the colours of the interface (system, light,
  dark), its size, its language, the hints of the modes, the toolbars.
- **Settings > Documents**: how a document opened for the first time is
  shown, whether it opens where it was left, asking before web addresses,
  how many recent documents are shown (and clearing them), where the file
  dialogs start.
- Fixed: a toolbar's right click sets all the toolbars, not only that one.
- Fixed: the AppImage opened the window for the newer commands of the
  command line (combine, export, form...).

## 1.5.0 — 2026-11-21

- **The menus in groups**: File, Edit and View have submenus (File > New,
  Export, Import and Security; Edit > Select, Arrange, Remove
  annotations; View > Panels, Annotations, Go to, Zoom, Page layout).
- **Toolbars as in KDE**: Settings > Toolbars (all) and the right click
  on a toolbar (that one): the position of the text (icons only, text
  only, alongside or under the icons), the size of the icons, locking
  them; the Customize dialog sets them for each toolbar too.
- **File > Export** (and `py-pdftools export`): the pages as pictures
  (PNG, JPEG, TIFF; a resolution; grey), the pictures of the document,
  and the text (Markdown, HTML, plain).
- **Splitting** at the bookmarks of a level (parts named after them) and
  by size (no part bigger than asked); one file per page named after its
  label (`py-pdftools pages --split-bookmarks`, `--split-size`).
- **The PDF version**: File > Save a copy > With another PDF version, and
  `py-pdftools pdf-version`; what the document uses that the version
  chosen does not have is named.
- **Page labels under the thumbnails, in every mode**: a label changed
  outside Foliate (Labels > Number this page, on the thumbnails' menu)
  was not seen, since only Foliate showed labels; the status bar now says
  which pages took which labels, or that they had them already.
- **Ctrl+A in the thumbnails** selects every page (elsewhere it still
  selects the annotations of the page); their menu has Select all the
  pages.
- Page labels are read through pikepdf when combining, exporting and
  splitting: the PyMuPDF of some distributions (Fedora's) misread some of
  them ("ageLabel2" for 2).
- py-pdfocr is named among the programs py-pdftools comes from.

## 1.4.0 — 2026-11-20

- **File > Save a copy > Smaller** (and `py-pdftools reduce`): a copy that
  takes less space, at one of four levels: pictures drawn again at 220,
  150 or 96 dpi (only those shown above it), fonts reduced to the
  characters used, what nothing uses taken out; the dialog shows where
  the bytes go.
- **Links made and changed**: the tool Link (J, in Annotate) draws a link
  to a page, an address or another PDF; a click on a link changes or
  removes it; Edit > Links makes links of the addresses in the text, or
  removes them all. Links of turned pages are now found where they are.
- **Forms filled in**: the panel Form (F6) has an editor for each field,
  and clicks on the page set check boxes and radio buttons. Numbers,
  percentages, dates and phone numbers are checked and shown in their
  format, and sums worked out, as the form's scripts ask, without
  JavaScript.
- **Form data**: exported and imported as JSON, CSV, XFDF or FDF; a copy
  with the form flattened; `py-pdftools form show | fill | table |
  flatten`.
- **Digital signatures** (File > Digital signatures; with pyHanko, an
  optional dependency): a self-signed digital ID made; the document signed
  visibly or not, certified, its fields locked, with a timestamp from a
  server if one is given; signatures checked (intact, valid, trusted, what
  changed after them), their signers trusted, the version each signed
  opened.

## 1.3.0 — 2026-11-20

- **File > Combine files** (and `py-pdftools combine`): one PDF made of
  several, or of some of their pages in an order, one file after another,
  with their links, annotations and form fields; their bookmarks under
  one for each file, as they are, or none; their page labels kept if
  wished. Protected files are read with their passwords.
- **File > New PDF from pictures** (and `py-pdftools from-images`): a PDF
  of photographs or scans, a page for each picture (each frame of a
  TIFF), as big as it is or on paper with a margin; photographs are
  turned as the camera says; it can then be opened in the mode OCR.

## 1.2.0 — 2026-11-20

- **Redact > Find text only covered**: text that is still in the file
  under a box, a picture or an annotation drawn over it, so that it looks
  redacted but can be copied or found. It is shown with what covers it,
  and boxes can be put over it, so that the redacted copy takes it out.
- **Hidden layers are removed** when sanitizing (a kind of its own in
  Remove hidden information) and when the redacted copy is cleaned: what
  the layers switched off hold is taken out of the pages, and the layers
  themselves, with their names.
- **File > Protect with passwords**: a password to open the document
  (AES-256), one for its permissions (printing, copying, comments and
  forms, pages, other changes), or both. A file protected only in its
  permissions now stays so when its annotations are saved, and in
  redacted and sanitized copies.
- The toolbars can be changed (Settings > Customize the toolbars, or a
  right click on a toolbar): their buttons and order, from every action
  of the menus, the tools and the modes; toolbars of one's own can be
  added and removed.
- Icons on the buttons of the modes, of the OCR toolbar and of the
  Impose panel.

## 1.1.0 — 2026-11-20

Moving through a document, in every mode. This release also brings the
changes of 1.0.0, which was not tagged or published by itself.

- **Bookmarks** (View > Bookmarks, F5): a panel with the document's
  bookmarks as a tree, with a filter. Its right-click menu adds a
  bookmark at the place shown, renames, moves, indents, styles or
  deletes them, or makes them from the headings of the text.
- **Links** are followed with a click (Ctrl+click with Select text): to
  their place in the document, to another PDF, or, after asking, to a
  web or mail address. Addresses written in the text are links too.
  Links that start a program are not followed.
- **Previous view and Next view** (Alt+Left, Alt+Right) go through the
  places jumped to by links, bookmarks, the page box and Find.
- **Opening at a place**: `book.pdf#page=12` or `#nameddest=intro`;
  each file opens where it was left, or as it asks; and, if the settings
  say so, the documents open at the end of the last session open again.
- **Two pages side by side** (Ctrl+Shift+2), with the first page alone as
  a cover if wished.
- More zooms: fit the height (Ctrl+8), fit the inked area (Ctrl+7),
  actual size (Ctrl+Shift+0), a percentage typed in the zoom box, and
  the tool Zoom to area (Z).
- Rotating the view (Ctrl+], Ctrl+[) without changing the file.
- Reading colours (View > Reading colours): white, yellow or green on
  black, light on dark grey, or colours of one's own.
- Full screen as a presentation (F11); pages with a display time turn by
  themselves, and those with a transition fade in.
- **Tabs and a split view**: File > Open in a new tab (Ctrl+T), or every
  document so; View > Split the view (`Ctrl+\`) shows two documents side
  by side.
- A document changed on disk by another program is opened again at the
  same place (after asking, if something is unsaved).
- The details of a page (label, size, paper, orientation, annotations)
  on hover over its thumbnail.
- Space held turns any tool into Hand; the middle button scrolls by
  itself; the gaps between the pages can be hidden.
- 466 tests.

## 1.0.0 — 2026-11-20

Not tagged; its changes were published with 1.1.0.

- **The mode OCR**, between Read and Redact (Ctrl+2): its panel chooses
  the pages, orders the languages, turns pages lying sideways, and sets
  below which confidence a word is doubtful.
- **Select text** (X), beside Hand in every mode: drag over text, across
  pages too; Alt+drag selects a column; double click a word, triple
  click a line. Ctrl+C copies it, and a right click highlights,
  underlines, strikes out, marks for redaction or finds it.
- **Running in the background** (Settings > General): when the last
  window is closed, the program goes on running with an icon in the
  tray, and `py-pdftools-gui` started again hands it its files, which it
  opens at once. File > Quit ends it.
- Settings > Performance: a memory profile (low, normal, high, or all
  pages) sets how many pages, tiles and thumbnails are kept and how many
  processes draw them; selections with transparency or as outlines; the
  antialiasing of text and of graphics.
- The menu of pages is in groups, with a heading that names the pages
  chosen, and submenus.

## 0.5.0 — 2026-11-20

- **Several thumbnails at once**: Ctrl+click and Shift+click choose
  pages without moving to them, in any mode, and a right click gives
  the menu of pages for them. They are Foliate's chosen pages too.
- The page box shows the label of the page shown and takes a label,
  (n) for the n-th page, or a number.
- A manager of OCR languages, in the settings, lists every language
  tesseract can read, and downloads, updates or removes its more
  accurate models.

## 0.4.0 — 2026-11-20

- **OCR**: Edit > Recognise text (OCR) (Ctrl+Shift+O) reads scanned
  pages with the tesseract program and writes their text, invisible,
  into the document, as one change that can be undone. Pages lying
  sideways can be turned first, and the doubtful words are shown beside
  their pictures to be corrected.
- The searchable copy uses the same engine, several pages at once.
- `py-pdftools ocr` does the same from the command line (`--lang`,
  `--pages`, `--rotate`, `--report`, `--languages`, `--download`).
- The hint of each mode shows over the pages for a few seconds, and
  again with Help > Tips for this mode (F1).
- The tests draw their windows on an X server of their own (Xvfb) when
  it is installed, not on the user's screen.

## 0.3.0 — 2026-11-20

Large documents.

- **Working copies on disk**, in `~/.cache/py-pdftools/work`, not in the
  temporary folder, which on Fedora is in memory: each change of a large
  document took as much RAM as the document. The history keeps the last
  ten changes of the document.
- A page that takes longer than 20 seconds to draw, or makes its process
  die, is shown grey with the reason and not tried again.
- Only the thumbnails near those in view are made, and at most 400 are
  kept: those of 200 scanned pages take 0.9 s instead of 30 s.
- **Deep zoom in tiles**: a large page is drawn whole at a lower
  resolution, and the part in view in sharp tiles of 1,024 pixels.
- 416 tests.

## 0.2.0 — 2026-11-19

- **Five modes**, in the order of the work on a document: Read, Redact,
  Annotate, Foliate (the former mode Pages) and Impose (Ctrl+1 to
  Ctrl+5). Each mode keeps its own arrangement of the window, also in
  the next session.
- **pdf2iso is included** (`core/pdf2iso.py`, from pdf2iso 2.1): PDF/A
  and PDF/X copies need only Ghostscript. The command line has
  `py-pdftools pdf2iso`.
- Fixes: the parts made by `pages --split-every` and `--split-at` keep
  the protection of the original and follow `--conform`; a comment
  longer than a page no longer breaks the summary of the comments; Save
  no longer fails with a TypeError after undoing a change of the
  document itself; changing the language of the interface keeps the
  unsaved changes; a page drawn without its annotations no longer loses
  them the next time.
- The code that the four programs had in several copies is now in one
  place each (`core/pdfdoc.py`, `core/matrix.py` and others). About
  1,900 comments in the code.
- The tests pass on Linux and Windows (407 tests). Manual pages.

## 0.1.0 — 2026-11-19

- First version: py-annotate, py-redact, py-foliation and py-imposition
  in one window and one command line, in English and Spanish.
- The window has four modes: Annotate, Redact (from py-redact), Pages
  (from py-foliation: page labels, headers and footers, watermarks, the
  order of the pages) and Impose (from py-imposition). Changes of the
  document itself are made on a working copy and undone with the
  annotations, in one history.
- The command line, `py-pdftools`, has `labels`, `view`,
  `header-footer`, `watermark`, `pages` and `impose`.
- Packages: an AppImage, a signed RPM for Fedora (also in Copr,
  `nivaca/py-pdftools`), and installers for Linux, macOS and Windows.
