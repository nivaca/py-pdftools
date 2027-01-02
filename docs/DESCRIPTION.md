How py-pdftools was made
========================

py-pdftools is a program for editing PDF documents: it annotates them,
redacts them, changes their page labels, headers, footers, watermarks and
the order of their pages, imposes them for printing, reads the text of
their scanned pages, and finds the pages of words for an index. Nicolas
Vaughan made it in November 2026 by bringing together six earlier programs
by the same author, each of which did one of those things: py-annotate,
py-redact, py-foliation, py-imposition, py-pdfocr and pdf-word-finder. Here
I explain how it was made, in a hundred and ninety-seven stages.

It is free software, under the GNU General Public License, version 3 or
later. The pages, the annotations and the redaction are the work of
PyMuPDF (GNU AGPL 3); the page labels, the layers and the imposition, of
pikepdf (Mozilla Public License 2.0), with reportlab (BSD) for the text of
imposition; the window is made with PySide6 (GNU LGPL 3).

Nicolas Vaughan is Associate Professor of Literature at the School of Arts
and Humanities of the Universidad de los Andes, Bogotá, Colombia.

1. A plan
---------

The four programs had grown side by side and shared much: the same way of
translating the interface, the same configuration file, the same call to
pdf2iso for PDF/A and PDF/X, the same packaging. But they were not made
alike. py-annotate and py-redact work with PyMuPDF, py-foliation and
py-imposition with pikepdf; py-annotate saves in the document, py-redact
always writes a new file, py-foliation keeps its changes in memory until
the file is saved; only py-foliation and py-imposition have a command line.

Before writing any code, these differences were settled. py-pdftools would
be a new package, with the code of the four copied into it, not a program
that depends on them; the old programs stay as they are. Both libraries
would stay, each doing what it already did well, instead of porting tested
code from one to the other. The window would be py-annotate's, whose pages
scroll one after the other, with a bar of modes on top: Annotate, Redact,
Pages, Impose. Saving would write the document in place, except for
redaction, which always writes a copy, as py-redact did. The plan was
written down in stages, and each stage was finished only when the tests of
the code it brought in passed.

2. The engines in one package
-----------------------------

The engines of the four programs went into four subpackages, `annotate`,
`redact`, `pages` and `impose`, with a script that copied each module and
rewrote its imports. What they shared went into `core`: the interface, the
configuration, the conversion to PDF/A and PDF/X, the rendering of pages in
processes of their own, and the reading of page lists. Of these, two had
the same name but did not do the same thing. py-imposition's page lists
refused a page beyond the last one and could keep the order of a list,
while py-redact's left such pages out and took open ranges (`12-`). The
module in `core` does both, with an argument for py-redact's way.

The four Spanish translations were put together in one file, about 2,250
texts. Thirty-five English texts had two different translations; most of
them were small differences of wording, but some were of meaning. "Left"
was *izquierda* as an alignment and *izquierdo* as a margin, and since a
text is found by its English, the margins now have their own text, "Left
side". The keys the old programs write in a PDF (their tags, their layers,
the history of an imposition) kept their names, so that the documents they
made are still read. At the end of this stage, 250 tests of the four
programs passed in the new package.

3. One command line
-------------------

py-foliation had ten commands and py-imposition thirty. The command line of
py-pdftools has groups: `labels show`, `labels set`, `view`,
`header-footer`, `watermark`, `pages`, and `impose` followed by any command
of py-imposition. I first wanted to spread py-imposition's commands into
the other groups (its stamps with the watermarks, its deleting and moving
of pages with `pages`), but its sequences and its `replay` name the
commands as they are, and they would break. So they stay together under
`impose`.

The two parsers were not written again. Their commands were put into one
tree, which gives the help and the completion scripts, and each command
still runs where it did. The completion scripts of py-foliation knew one
level of commands; now they know two. The scripts for fish needed a
function of their own, because py-imposition has a command called `impose`,
the same as its group, and the usual conditions of fish could not tell
"impose" from "impose impose".

4. A window with modes
----------------------

The window of py-annotate came first, with its tests, and then the bar of
modes. A mode brings its toolbars, its panels and its menus, which are
shown while it is on, and says which annotations are its own. The canvas
lets the mouse go through the others: they are shown, but they cannot be
selected, moved or erased, and the list, the Edit menu and the selection
work only on those of the mode.

5. Redaction boxes as redaction marks
-------------------------------------

py-redact kept its boxes in a list of its own and drew them on a canvas of
its own. Looking at what a box holds (a rectangle, a fill, a text to write
over it, its alignment, whether the text repeats), I saw that it is almost
exactly the redaction annotation of PDF itself, `/Redact`, which marks what
is to be removed without removing it. So a box became an annotation of a
new kind, `redact`, with three new fields: the text written over it, whether
it repeats, and the pages it goes on, kept in a key of its own. The canvas
of py-annotate draws, moves, resizes and undoes them like any annotation;
saving the document keeps them in it, not applied; and the marks made by
other programs are read as boxes. A box that goes on other pages is shown
on each of them.

Some details came out of this. py-redact's engine applied every redaction
mark of a page, and a box saved in the document would have been applied
twice; now the marks are taken out before the boxes are applied. A copy
with the annotations flattened into the pages would have painted a box
over text that was still in the file, which looks redacted and is not, so
flattened, OCR and printed copies leave the boxes out. The redacted copy is
made from the file, as py-redact made it, and so the window asks to save
the other changes first. It is never written over the document open.

6. Working copies
-----------------

py-foliation kept its changes in memory and made them only when the file
was saved, with a temporary copy to preview them. In py-pdftools the pages
are drawn by PyMuPDF, with the annotations on top, and a change of the
labels or of the order of the pages has to show at once, with the
annotations going with their pages. So each change of the document itself
is made on a working copy: the document, with its annotations as they are
in the window, is written to a file of the window's own, the change is made
there with pikepdf, and the window goes on with that file. Save writes it
as the document. Each change is a step of the history, so Undo goes back
through them as it goes back through the changes of the annotations.

The first test of this found a fault: after a change and its undo and redo,
saving wrote an annotation twice. When it saves, the window passes on the
annotations it read from the document, so that they are not read again; with
a working copy, those were the annotations of the original file, not of the
copy, which already had the new one. With a working copy, the file is now
read.

7. The mode Pages
-----------------

The dialogs of py-foliation (headers and footers, watermarks, arranging the
pages, several files at once) came across nearly as they were. Their
preview used QtPdf, which py-pdftools does without, and is now drawn with
PyMuPDF, as the window draws its pages. The panel has the table of the
ranges of labels and the list of the pages with their labels; the labels,
the view when the document is opened and the headers and footers are read
from the document as it is, not kept apart. The actions on pages needed a
few icons py-annotate did not have, and they were drawn in the same plain
style as its own.

8. The mode Impose
------------------

py-imposition's window has its own layout: a tree of commands, a form made
from the command line, and the document beside the result. Rather than
taking it apart, the whole window lives in the window of py-pdftools, as a
widget that takes the place of the pages while the mode is on. It imposes
the document open, with its unsaved annotations and changes written to a
copy first, and runs each command as `python -m py_pdftools impose` in a
process of its own. Apply makes the result the document, a step of the
history; Undo apply is the window's Undo.

9. Packaging
------------

The packaging is py-annotate's, with two commands now: `py-pdftools`, the
command line, and `py-pdftools-gui`, the window. The installers link both;
the AppImage starts the window, or the command line if its first argument
is a command. The icon shows a page with what the four programs do to it:
a line highlighted, a line blacked out, its number on a label tag, and the
crop marks of a sheet. The manual pages are made from the help of the
command line, in English and Spanish, so they cannot say what the program
does not.

Building the RPM brought out the last fault. Fedora's PyMuPDF, version
1.28, reads the optional `/Type /PageLabel` of a range of labels as its
prefix, so the labels came out as "ageLabeli", "ageLabelii"; PyMuPDF 2.1,
the one the program installs from PyPI, reads them right. The window and
the exports now read the labels with py-foliation's engine, which reads the
label tree as it is.

10. Faster changes
------------------

With a book of 300 pages and 3,000 annotations, a change of the page labels
took almost two seconds, and Undo and Redo one each. Measuring showed why:
the annotations were read twice for each change, about a second each time,
once to write them into the document and once to read them back from the
new file. Both readings could be spared. The window now keeps the
annotations as the file it shows has them, checked against the time and
size of that file, and passes them on, so the file is not read before it is
written. Page labels, which are only an entry of the catalog, are written
by PyMuPDF while the annotations are written, as direct objects, and since
PyMuPDF keeps the numbers of the objects, the annotations are not read
again either. Undo and Redo take the annotations from the history instead
of reading them from the file.

Two more things were slow with many annotations: taking them out of the
copy of the document the window draws from (each one loaded and deleted
apart), and reading them, which loaded every annotation even when it was
known. Now both go by the numbers of the objects: the list of annotations
of each page is written anew, and only the annotations not known are
loaded. A test compared the old and the new ways on a document with every
kind of annotation, replies, groups, a link and a pop-up: the same
annotations, and pages drawn alike to the pixel. A change of labels now
takes 0.3 seconds, Undo and Redo less than a tenth, saving 0.3 instead of
1.2, and the tests run in 28 seconds instead of 42.

11. pdf2iso, included
---------------------

The copies as PDF/A and PDF/X were made, from the start, by pdf2iso,
another program of mine: a single script that prepares a PDF with pikepdf,
has Ghostscript convert it, and checks the result. Until now it had to be
installed apart, and was looked for on the PATH and in `~/bin`. Now it is a
module of the package, `core/pdf2iso.py`, run in a process of its own with
the program's own Python, and a command, `py-pdftools pdf2iso`, with its own
options. Two things had to change in it. As a script, it stopped the
program when pikepdf was missing or too old, and a module must never do
that when it is imported; and its parser was taken out of its `main`, so
that the command line of py-pdftools can include it. Only Ghostscript is
still a program apart, and the window now says that it is Ghostscript that
is missing, not pdf2iso. The setting that named a pdf2iso remains, for
another one, and the tests use it to put fake ones in its place.

12. Modes as arrangements
-------------------------

At first the modes were four, one for each program. A fifth came first in
the bar, Read, with only the pages and their thumbnails, and the mode
Pages was named Foliate (its key in the settings stayed `pages`, so that
the mode a user left the window in is still found). The modes are now in
the order of the work done on a document: Read, Redact, Annotate, Foliate,
Impose. And each mode keeps its own arrangement of the window: when it is
left, the state of the toolbars and panels (Qt's own), the thumbnails and
the width of the pages beside them are kept in the settings, and given back
when the mode is chosen again, then made to show only what belongs to the
mode, whatever the state says. The tests showed something unrelated on the
way: Qt reads where the settings are only once in a process, so all the
tests shared them, and the mode one test left the window in was the first
mode of the next. Each test now starts with them cleared.

13. Fixes, and one copy of each thing
-------------------------------------

When I commented the code, I marked as TODO what looked wrong, and then
fixed the worst of it, each with a test that failed first. The parts of a
document split by `pages --split-every` lost its password, and ignored
`--conform`. The summary of the comments made pages without end when one
comment was longer than a page. In Impose, two methods had one name, so
choosing another output of a command did not show it. A process that drew a
page without its annotations then drew it so also when they were wanted.
Changing the language of the interface lost the changes not yet saved in
Foliate. And the dialogs of headers and footers accepted a setting typed
just before OK without checking it.

Then I looked for duplicated code, with pylint and with a comparison of
the syntax of every function. The four programs had brought copies of the
same things: opening a PDF, rectangles and colours, the words under the
mouse (annotate and redact), the matrices of PDF (three copies, in
imposition and the stamps), the command `interface`, the fields shared by
headers, footers and watermarks, the field of pdf2iso in three settings
dialogs, a colour button, a colour menu, and the question about unsaved
changes. Each is now in one place: `core/pdfdoc.py`, `core/matrix.py`,
`core/interface.py`, `stamps.StampSettings`, `gui/conform_field.py`,
`gui/props.py`, `gui/colors.py` and `gui/files.py`.

The tests on GitHub had failed from the start, which I had not seen. On
Ubuntu qpdf and pdftotext were missing; on Windows, also a file still open
cannot be removed with its folder, `SIGALRM` does not exist, and pdftotext
read a rotated text in another order. The workflow now installs the tools,
the tests that need them are skipped where they are missing, the text of
headers and watermarks is read with PyMuPDF, and the temporary folders are
removed even with a file still open.

14. Large documents
-------------------

I was told that large documents gave trouble, and could not see it at
first: a document of 5,000 pages opened in half a second, and one of 1 GB of
scanned pages in two hundredths, since PyMuPDF reads the pages only when it
needs them. What was slow came after. The thumbnails of 200 scanned pages
took 30 seconds, one at a time, each decoding the whole picture of its page.
At a deep zoom a page was drawn whole, up to 40 million pixels, and enlarged
beyond that, so it went blurred. A page that took too long held its process,
and one that made the process die sent every later page to be drawn in the
window itself, which could die with the next. And, the worst of it, the
working copies were in /tmp, which on Fedora is in memory: each change of a
1 GB document kept another gigabyte of RAM, for undo.

To see how another editor does it I read the code of PDFCraft, an editor
written in Rust, with four agents, one for each part. It holds the whole
file in memory (two or three copies while it edits), which py-pdftools
need not do; but it orders its work better, and I took four things from it.
Each lane of the rendering processes now has several, and a page that takes
more than 20 seconds, or makes its process die, is shown grey with the
reason, its process replaced, and is not tried again. Only the thumbnails
near those in view are made, after the pages in view, and those far away
are forgotten beyond 400: the ones in view are ready in less than a second.
A page that would be longer than 4,096 pixels is drawn whole at most 2,048
pixels long, and the part in view in tiles of 1,024 pixels at the full
scale. The working copies went to the cache folder, on disk; a change made
with pikepdf starts from the file shown when it has the annotations already,
one write of the whole document less; and the history keeps the last ten
changes of the document.

On the way I found that the scripts of the virtual environment still named
the folder where the project was before, so `pytest` ran with the system's
Python and the installed package, not this one; `uv sync --reinstall`
wrote them again.

15. OCR
-------

There was OCR already, from py-annotate: a searchable copy, read through
PyMuPDF, which carries its own Tesseract and needs only its languages. I
wanted the newest Tesseract, the one the system installs (5.5.4), and the
confidence of each word, which PyMuPDF does not give; so py-pdftools now
runs the tesseract program itself, page by page, in processes of its own,
several at once. Each page is drawn at 300 dpi and read as a table of words
(TSV), with their places and their confidence. The first try returned no
words at all: given a folder of languages of its own (--tessdata-dir), as
py-pdftools gives it, tesseract no longer finds its configuration file for
the table, and quietly gives plain text; the table is asked for with a
setting instead.

The text now goes into the document itself (the mode OCR, of its own,
between Read and Redact, since marking text needs it), as a
change of it, undone and saved like the others; the searchable copy stays.
The pages can be chosen, and those lying sideways turned first, with
Tesseract's model of orientation, osd; I checked by turning a page every
way that its "Rotate" is clockwise, as PDF's own. The words it was unsure
of are shown beside a picture of themselves, to be corrected before the text
is written. The settings download its more accurate models (tessdata_best)
into a folder of py-pdftools, and for each run a folder of links gives
tesseract, for each language, the better model if there is one. The command
line has `py-pdftools ocr`. Tesseract is optional: without it, there is no
OCR, and its tests are skipped. The OCR is that of py-pdfocr, my program
that reads scanned pages on the command line: the same engine, the same
command, the same languages and models; only the window, and the words
corrected beside their pictures, are py-pdftools' own.

16. The window, as one works in it
-----------------------------------

The last requests were about working in the window, and for most of them I
read again how PDFCraft does it. The thumbnails take several pages now, with
Ctrl and Shift, without moving the view, in any mode, and their right click
gives the menu of pages Foliate had: the pages chosen there and in Foliate's
list are the same. The box of the page shows its label (iv, 12v), and takes
a label, (n) for the n-th page, or a number. OCR became a mode of its own,
between Read and Redact, since marking text needs the text first: its panel
chooses the pages, ticks and orders the languages, and sets how sure is sure
enough; a manager of languages lists every one tesseract can read, and
downloads or removes its better models. A tool to select text, beside Hand
in every mode, selects as in a text editor: by dragging, across pages too, a
column with Alt, a word or a line with two or three clicks, and offers to
copy, mark, redact or find what it selected. The menu of the pages, long by
then, went into groups: the actions used most at its top, and submenus for
moving, inserting, labels, headers and watermarks, and the view on opening,
under a heading that names the pages.

Two settings came from the help of other programs. One keeps py-pdftools
running when its last window closes, with an icon in the tray, so that the
next document opens at once: a second start gives its files to the program
running through a local socket. Its test failed while the second start was
a thread of the test itself, and passed once it was a process of its own,
as it really is; and a socket's path in a long folder was refused, which a
short name now avoids. The other is a page of performance: how much memory
the window may use (the pages and thumbnails it keeps, how far ahead it
draws, how many processes draw), whether selections are drawn with
transparency, and whether text and graphics are smoothed, which MuPDF lets
set apart.

I also learnt to keep my hands off the files while a release is being made:
it packages the folder as it is, and I had started on the next change during
its tests.

17. Moving through a document
-----------------------------

Then I read PDFCraft's code once more, this time for what a reader of
PDFs expects when moving through a long document, and made fifteen
changes, one commit each. The bookmarks became a panel common to every
mode, a tree with a filter, and they can be edited there: added at the
place shown, renamed, moved, indented, made bold or coloured, or made
from the headings, which are the lines in the three largest sizes above
the size of the body. Links are followed, and also the web and mail
addresses written in the text, which most documents do not make links; a
web address is opened only after asking. Every jump (a link, a bookmark,
the page box, Find) goes into a history, gone through with Alt+Left and
Alt+Right as in a browser. A document opens where it was left, or as it
asks to be opened, and `book.pdf#page=12` opens it at a page.

The view got two pages side by side, with the first one alone as a cover
if wished, which made the canvas lay out rows of pages and not pages; more
zooms, one of them to the inked area of the page, found on a small grey
drawing of it; the pages turned in the view only; reading colours, made
with PyMuPDF's tint_with, for the pages in view and not the thumbnails;
full screen as a presentation, where a page with a display time turns by
itself; the details of a page on its thumbnail; Space as Hand for a
moment and the middle button for scrolling; and the gaps between the
pages, which can be hidden.

Tabs were the largest change. Each tab is a whole window of its own,
with its menus, panels and undo, put inside a window of tabs, which can
show two of them side by side. Two problems came out. With two windows in
view, their shortcuts were the same keys in the same window, so they now
act only where the focus is. And the window of tabs, when it closed,
deleted the windows inside it, which other tests still found in the list
of windows: a tab closed now leaves its window as a closed window stays,
hidden. Reloading a file changed by another program was simple, but its
first version named an attribute `_stamp`, which hid the method that
makes stamp annotations; one test of annotations found it.

18. Security, and toolbars to measure
------------------------------------

From the same reading of PDFCraft came three things about security, and
the Redact mode had already done half of them. Removing hidden
information was there, so it only got one kind more: hidden layers.
PyMuPDF has no function that takes out what a layer switched off holds,
so I wrote one. It reads each content stream with pikepdf, drops what is
marked with a hidden layer (also through the combinations of layers that
PDF allows), and the pictures and forms drawn with one; then it removes
the annotations of those layers and the layers themselves, since their
names can say too much. The redacted copy, when it is cleaned, does the
same. A small surprise was that PyMuPDF reports every layer as switched
on, so which ones are off is read from the catalog.

The check for text only covered is new. Many documents are "redacted"
by drawing a black box over the text, and the text stays in the file,
where anyone can copy it. The check follows the order in which the page
is drawn: a box drawn after a text, and over it, covers it; one drawn
before is a background. Only black or white boxes count, and nearly so,
since one of a colour is likely a highlight, through which the text shows;
pictures and annotations that hide what is under them count too. The
first version took the annotations from PyMuPDF's list of annotations,
and then found each of them a second time among the drawings, because
the drawings of a page include those of its annotations; a yellow
highlight came out as a box. Now whatever is drawn inside an annotation
belongs to it, and the annotation decides. I ran the check on fifty-two
PDFs I had at hand, and it found nothing in any of them, which is what it
should find. What is found can be covered with redaction boxes at once,
and the redacted copy takes it out.

Passwords are set from File: one to open the document, one for its
permissions, or both, with AES-256 through pikepdf. The protection is
changed or removed only with the permissions password. Writing this, I
found that a file with only a permissions password lost it when its
annotations were saved, because the program kept the encryption only of
files that ask for a password to open; it now keeps it for these too.

Last, the buttons of the modes got icons, and so did the few buttons left
without one, and the toolbars became editable: the buttons of each one and
their order, from every action of the menus, and toolbars of one's own. Each
action is kept by the name of its attribute in the window, which does not
change with the language. The first icons I drew had names that the icon
theme of the desktop also had, so the theme put its own in their place, the
same gear for two different buttons; they have names of their own now.

19. Combining files, and PDFs of pictures
----------------------------------------

The next two things from PDFCraft were about making a new PDF out of
others. Combining files was simple with PyMuPDF, which copies the pages
of one document into another with their links, annotations and form
fields, and renames the fields when two files have one of the same name.
What it does not carry over are the bookmarks and the page labels, so I
made those myself. When only some pages of a file are taken, the file is
first reduced to them in memory, which keeps the links between them; but
that also drops all of its bookmarks, so they are read before and moved
to the new places of their pages, and the levels are mended where a
bookmark of a page left out had others under it. The page labels are
read page by page and written again as ranges: numbers that follow one
another make one range, and any other label a range of one page.

A PDF of pictures was simpler than I expected. I meant to turn
photographs by the orientation the camera writes in them, and found that
MuPDF already does it when it opens a picture. Each picture becomes a
page as big as itself, or is put on paper of a size, as large as fits
within a margin; and the new PDF can be opened in the mode OCR, since a
PDF of scans is usually wanted for its text. Both are also commands,
`py-pdftools combine` and `py-pdftools from-images`; in the first,
`book.pdf:1-3,7` takes only those pages of a file.

20. Smaller files, links, forms and signatures
---------------------------------------------

The last group of things recommended by the reading of PDFCraft took
the longest. Making a file smaller was quick to write, but its first
results were odd: PyMuPDF's function for drawing pictures again only
halves them, so a picture asked for at 150 dpi came out at 300. It takes
a set of options of MuPDF itself, and with those the pictures are drawn
again at the resolution asked, cubically, and only those shown above one
and a half times it; scans in black and white keep at least 300 dpi, and
a picture that would grow is left as it was. Writing objects in streams,
which saves a good part of a file, broke files that are encrypted, so it
is done only for those that are not.

Links can now be drawn and changed with a tool of their own. PyMuPDF
gives the area of a link as the page is shown, but writes it as the page
is in the file, before it is turned; and it changed a link of a turned
page into one somewhere else. So a link changed is removed and written
anew, in the space of the file. This also showed that the program had
been turning the areas of links twice, and clicking on links of turned
pages missed them.

Forms took three steps. Filling them in is done in a panel with an
editor for each field, and with clicks on the page for check boxes and
radio buttons; each value is a change of the document, undone like the
others. PyMuPDF would not empty a text field, so text values are written
through MuPDF itself. Then the scripts: almost every form calls a handful
of standard functions, to show a number as money, to check a date, to
add up some fields. I wrote those functions in Python, reading their
calls out of the scripts, so no JavaScript engine was needed. A field
keeps its value plainly and shows it formatted, as forms do. The data of
forms goes in and out as JSON, CSV, XFDF and FDF, and the forms of many
filled copies can be put in one table.

Signatures use pyHanko, which Fedora does not have; it is an optional
dependency, installed by the AppImage and the installers, and the menu
says how to install it when it is missing. A digital ID of one's own is
made with the cryptography library. pyHanko places a signature in the
coordinates of the PDF, counted from the bottom, so the area dragged on
the page is turned back and moved there. It could not sign a file that
PyMuPDF had encrypted (PyMuPDF writes the encryption dictionary in a way
pyHanko does not read), but it signs those that pikepdf encrypts, as File
> Protect with passwords does. Checking signatures works offline: a
signer is trusted when their certificate is among those kept as trusted,
and the version a signature signed can be opened.

21. Menus in groups, toolbars as in KDE, exports
-----------------------------------------------

By then the menu File had grown to more than twenty entries, and View
nearly thirty. I did not rewrite the code that builds them, which is
spread over the window and its parts; a module of its own takes the
actions as they were made and puts them in submenus (New, Export, Import
and Security in File; Select, Arrange and Remove annotations in Edit;
Panels, Annotations, Go to, Zoom and Page layout in View). The first
time, one menu came out with a leftover: the digital signatures, whose
actions had moved to Security, still had their own empty submenu. Now an
action the arrangement does not name goes at the end, so none is lost,
and a submenu whose actions are all elsewhere counts as placed. I meant
to test that a shortcut still works inside a submenu, but under a virtual
X server keys do not reach a window that is not active, with the old menus
as with the new; the test checks instead that each of those actions is
still in a menu of the bar, which is what makes Qt find its keys.

The toolbars got the settings of KDE: the position of the text (icons
only, text only, beside or under the icons), the size of the icons and
whether they can be moved, for all of them from Settings, or for one
from its right click. The old option of labels under the icons is read
as one of these.

Then three things to do with files. The pages are exported as pictures:
PyMuPDF writes PNG and JPEG but not TIFF without Pillow, so the program
writes its TIFF files itself, a small writer of the format compressed
with Deflate, which ImageMagick reads as it should. The text is exported
as Markdown, its headings guessed from the size of the letters. Splitting
learned to cut a document at its bookmarks, naming each part after its
bookmark, and by size: a part is measured as it is written, its length
first guessed from the average size of a page and then shortened or
lengthened until it fits. Last, a copy can say it is another version of
PDF. Lowering the version only changes what the file says, so the program
names what the document uses that is newer than the version asked;
object streams, which came with 1.5, are written plainly below it, and a
document encrypted with AES-256 cannot go below 1.7.

22. A quicker start, and more settings
--------------------------------------

The program could already wait in the background after its last window
closed, and a second start then handed its files to it through a local
socket. Two things were left. The first start of the day was still a cold
one, so a setting now puts py-pdftools in the desktop's own autostart (a
.desktop file on Linux, the folder Startup on Windows, a launch agent on
macOS), which starts it at login in the tray, without a window. And each
document opened from outside still built a window, about half a second;
now the program keeps one ready, hidden, and the document takes it in
about two hundredths of a second, after which another is made. A window
made before a setting changed would show it as it was, so one made with
other settings is not used. A start that only needs to know whether the
program runs asks it with a message of its own, which opens nothing.

The settings got two pages, Appearance and Documents: the colours of the
interface (Qt's own scheme where it has one, a palette of Fusion where it
is older), its size, its language, the hints of the modes, the toolbars,
and how documents open, what is remembered of them, links, the recent
ones and where the file dialogs start. A toolbar's right click now sets
all of them, as I expected it to, and not only the one clicked.

Two faults were found on the way. The launcher of the AppImage had a list
of the commands of the command line, written before eight new ones, so
those opened the window; it now gives the window only what it can open, a
file, and the rest to the command line. And the scripts with which these
changes were tried by hand, which gave the window a home folder of its
own, still wrote my own settings: the desktop sets XDG_CONFIG_HOME, which
Qt reads first. The tests had always set it; the scripts now do too, and
what they had left in my list of recent documents was taken out.

The text of the pages looked a little blurred to me. I measured first: on
my screen, at its own scale, the window showed what MuPDF draws pixel for
pixel, so the blur was not in the window but in MuPDF's way of drawing text,
which keeps the shapes of the letters exactly and does not snap them to the
pixels, as the desktop's fonts are, so their edges are grey. Fewer levels of
antialiasing changed almost nothing; a gamma that darkens those grey edges
did. It is a setting, Text on the pages, sharper by default.

Text still looked soft when the pages were zoomed out, where a letter is a
few pixels tall. I measured again, at several zooms: the window showed
MuPDF's pixels exactly, so the softness was still in the drawing. I put
eight ways of drawing the same page side by side, at 70 and 100 per cent,
and chose by eye on my own screen: the gamma followed by an unsharp mask
(Pillow's, which reportlab already brings), which makes the edges of the
letters steeper. Sharper has a light one, Sharpest a stronger one; drawing
the page larger and reducing it, or with fewer levels of grey, did less.
The mask adds about twenty milliseconds to a page, in the processes that
draw them.

23. A user manual
-----------------

The READMEs had grown into a long list of what the program does, but they
did not explain how to do it. I made two templates in LaTeX, one in English
and one in Spanish, and the manual was written in them: how to install and
start the program, the window, each mode, the work on whole files, the
settings, the command line and the keys, with a section on what to do when
something goes wrong.

Its pictures are made by a script, tools/manual_images.py, as the pictures
of the READMEs are: it makes sample documents (an essay with bookmarks and
labels, a form, a scanned page, a page with black boxes drawn over a name),
opens them in the window, offscreen, and saves the window in each mode and
the dialogs the manual explains, 34 in each language. It runs with a home
folder and a configuration of its own, so it never reads or writes mine,
and it hides the temporary folders it uses, which would otherwise show in
the status bar and in some fields. The pictures can be made again whenever
the window changes. Each manual ends with an index of about six hundred
entries, made with makeindex (latexmk runs it, with a style of its own that
puts a heading at each letter); the entries were put before the paragraphs
that name each term, from a list of terms in both languages, and the
Spanish ones sort their accented words as if they had none.

Writing the manual was also a way to check the program, since each
sentence had to be compared with the code. It found one old mistake: the
READMEs still said that the right click on a toolbar sets how that one
toolbar looks, while since stage 22 it sets all of them.

24. A bar of pages, fewer bubbles, the properties of a PDF
----------------------------------------------------------

Using the program every day, I missed three things I had in other PDF
viewers, and one thing bothered me. Moving to the first or the last page
needed the keyboard or the menu, so a toolbar now does it, at the bottom of
the window: First page, Previous page, a box with the page shown and how
many there are, Next page, Last page. Its box had to be an action of its
own, a widget action, so that it could be put on any toolbar in Customize
the toolbars, like the buttons; Qt makes a box for each toolbar it is put
on, and all of them follow the page. The bar is hidden in Impose, which has
no pages to move through.

The hints shown over the pages when a mode is chosen, and the tooltips over
every button, were more than I wanted once I knew the program. Both are
now off at first, and Settings > Appearance turns them on; F1 still shows
the hint of a mode. Qt has no switch for all tooltips at once, so an event
filter of the application drops the events that ask for them while the
setting is off. A test that applied the settings left that filter in
place, and a later test of the tips of the thumbnails failed; the tests
now take it away after each one.

File > PDF properties shows what a document is (its metadata, its file,
its pages, whether it is tagged, signed or encrypted, what it does not
allow) and the fonts it uses, with the pages of each. A font may be in a
file several times, one subset for each chapter, as LaTeX makes them; the
dialog shows it once, with all its pages. Looking at our own manuals with
it showed that their PDFs had no title and no author, so now they have.

25. Settings that fit, and fewer duplicates
-------------------------------------------

In a Settings window smaller than its contents, the form squeezed its rows,
and the texts under a field, which wrap, ended up under the next field. Each
tab made of a form is now in a scroll area: when the window is too short, it
scrolls; it is never narrower than its checkboxes, so it only scrolls up and
down.

The settings still had a field to name another pdf2iso, from the time when
it was a program apart; it is part of py-pdftools now, so the field was
taken out of Settings and of the settings of redaction, with a small dialog
of Impose that asked for it and that nothing opened any more. The
configuration file can still name one, which the tests use to put a script
of their own in its place.

With the new toolbar of the pages, the buttons Previous page and Next page
were twice at the top and the bottom of the window; they stay only on Page
navigation, and the toolbar Navigation keeps the history of the places
jumped to and the tools to select text, move the pages and zoom to an area.

A window of tabs with a single document showed a bar with a single tab,
which only took room. It is now hidden until there are two (Qt hides it by
itself), unless a new setting asks to show it always; with the view split
it is always shown, since the menu of each tab, which takes it back to the
other side, is on that bar.

The box of the page and the box of the zoom were fixed above the pages, in
a row of their own. They are now on a toolbar, Page and zoom, which can be
moved anywhere or hidden like the others; the widgets are the same, so all
that used them still does. Its contents cannot be changed in Customize the
toolbars, which works with actions and not with widgets; the box of the page
can go on any toolbar through Page navigation.

26. A word index, from pdf-word-finder
--------------------------------------

pdf-word-finder, another program of mine, finds the words of a list in a
PDF and gives the pages where each appears by their labels, as lines for
the index of a book. It was small and well divided (the text, the
patterns, the search, the report), so its search and its report were
copied into one module, pages/wordfinder.py, with their rules unchanged:
whole words by default, phrases that may be split across lines, words
split by a hyphen joined again, regular expressions after re:, accents
ignored if wished, the Spanish alphabetical order. Three things changed.
It read the PDF with pypdf, and its labels from pypdf too; here the text
comes from PyMuPDF and the labels from the same reader as the rest of the
program, and the window passes its own labels, so that the search follows
what Foliate shows, saved or not. Its messages were in Spanish only; here
they are in English, translated as the rest. And its window, in tkinter,
became a dialog of the window, Edit > Word index, while its command line
became py-pdftools find-words, with the same options. Its tests came with
it, on a document made with PyMuPDF instead of pypdf.

27. The menu of the thumbnails, in every mode, and extracted pages in a tab
------------------------------------------------------------------------

The right click on the thumbnails offers to read the pages chosen with OCR
in every mode, as the READMEs said; but the item was grey everywhere except
in the mode OCR. It took its state from the action Recognise text, which
belongs to that mode, and the window turns off the actions of a mode while
another one is on. It now looks at what it needs, a document and tesseract.
A test opens the menu in three modes.

In the same menu, Extract to a new PDF wrote the new file and said where;
it now also opens it, in a new tab beside the document, since one usually
wants to see what was extracted.

A change of the toolbars seemed not to be kept: text beside the icons,
chosen with a right click, was gone after closing the window and opening
another document. It was kept; but only the window where it was chosen
showed it, and the others open, in tabs or windows of their own, went on
showing the toolbars as they were, until the program started again. A
change of their look, of their lock or of their buttons now goes to every
window open, and is written to the disk at once.

28. Green again on Windows and Ubuntu
-------------------------------------

The tests also run on GitHub, on Ubuntu and on Windows, against the program
installed by its installers. Every run had failed for a long while, and the
mails of GitHub said so. On Ubuntu, Python aborted at the first window: the
tests start an X server of their own where Xvfb is installed, and the
runners have it, but not the libraries of Qt's plugin for X; they now draw
offscreen there.

Windows found more, two of them faults of the program. The CSV of the data
of a form, and the table of many forms, had an empty line after each row:
csv ends its lines with \r\n, and saving the text as text made them
\r\r\n. Protect with passwords failed: it writes the protected file over
the document, which the window kept open, and Windows does not let a file
open be replaced. It now closes the document first, as saving does, and
shows it again if the protection fails. Looking for what else kept the
file open, I found the processes that draw the pages: each keeps a few
documents open, so on Windows saving could fail too, once a page had been
drawn. There they now read the document into memory and let the file go.
The other three faults were of the tests: one wrote over a file it still
had open, one expected the place where Linux starts programs with the
session, and one replaced, as another program would, a file the window
had open, which Windows does not allow.

29. A package for Debian and Ubuntu
-----------------------------------

The AppImage runs on Debian and Ubuntu, but it does not install itself: no
menu entry, no manual, no command in the PATH. I made a `.deb` as well
(`tools/bundle-deb.py`). The usual way, a package that depends on the
system's Python, was closed: Debian 12 has Python 3.11 and Ubuntu 22.04
has 3.10, and py-pdftools needs 3.14. So the package is made from the
AppImage, unpacked: its Python, with Qt and the libraries, goes to
`/opt/py-pdftools`, and two small scripts in `/usr/bin` start the command
line and the window with it. The menu entry, the icons, the metainfo and
the manual pages (in English and Spanish) go where Debian expects them. It
depends only on the system libraries Qt needs, and recommends tesseract and
Ghostscript.

Debian's own tools are not on Fedora, where I make the releases, so the
script writes the package itself: a `.deb` is an ar archive of three
members, the version of the format and two tars (the control files and the
files to install), which GNU tar makes with root as the owner of every
file. I installed it in containers of Debian 12 and Ubuntu 22.04: the
command line imposed a booklet, the window opened a document, and removing
the package left nothing behind. `tools/release.py` now makes it after the
AppImage and attaches it to each release.

30. Bookmarks only when asked for
---------------------------------

The bookmarks panel kept appearing by itself. Two things showed it: many
PDFs ask, in their catalog (`/PageMode /UseOutlines`), to open with their
bookmarks shown, and the window obeyed; and each mode kept its own
arrangement of panels, so a panel opened once came back in the next
session. Now the panel is hidden when the program starts, a document's
request no longer opens it, and changing modes leaves it as it was. Only
F5, or View > Panels > Bookmarks, opens it. Later, the check of the
configuration (stage 34) found that F5 was also Preview in Impose, where
both actions were on at once, so Qt ran neither; in Impose, which shows no
pages, the bookmarks panel is now put away, and comes back on leaving it.

31. Tooltips on the toolbars
----------------------------

The setting Show tooltips, off at first, hid every tooltip, those of the
toolbars too, and most of their buttons have only an icon. The filter of
the application that drops the requests for tooltips now lets through
those of any widget inside a toolbar, so the setting governs only menus,
fields and dialogs. A script that went through every toolbar found the
items with no tooltip of their own: the count of pages, the fields of the
toolbar of Impose and their labels, and Undo apply. Each has one now. The
count of pages beside the box of the page also got a little room before
it: the two touched.

32. Quick find
--------------

Find and highlight is a dialog: good for marking what is found, slow for
only looking for a word. I added a box to the toolbar Find
(`gui/quickfind.py`), which uses the same search (`annotate/search.py`,
here without minding capitals or accents). Enter goes to the next place,
from the page shown, Shift+Enter to the previous one, and each place is
shown for a moment, as the dialog shows it; beside the box, "3/17". The
box is an action of its own, like the box of the page, so it can be taken
off a toolbar or put on another one. Ctrl+Shift+F puts the cursor in it;
if no toolbar shows it, the dialog opens instead. Esc had to be claimed by
the box itself, since a shortcut of the window took it first.

33. Thumbnails in the middle
----------------------------

The thumbnails are a list in its icon mode, one column, each cell as wide as
a thumbnail and its margin; a panel made wider left the column on its left
side. The list does not centre an item in a wider cell, so both must grow:
the cells are now as wide as the panel, laid out again when it changes
width, and a delegate of the list makes each item as large as its cell,
which the list then draws in the middle. A first try that changed the size
of each item was dropped: with thousands of pages, it would run through all
of them at each change of width.

The thumbnails also stopped showing a page's number in the file beside its
label ("2  1"), and the count by the box of the page stopped showing it
("2/5"): two numbers for one page were confusing. A page is now shown by
its label, or by its number if it has none. Only Foliate's list of pages,
which is for setting the labels, keeps both.

34. A check of the configuration
--------------------------------

Settings > General has now a button, Check the configuration, that lists
what py-pdftools needs and whether it has it, each item with its status and
what to do. The checks that need no window are in `core/health.py`: the
version of Python and of the libraries, pyHanko, the configuration file
(whether it can be read, whether its folder can be written to, and which of
its values are not valid or known to this version), tesseract and the OCR
languages chosen, Ghostscript, and the free space of the temporary folder.
Two details needed care. PySide6 is installed as `PySide6_Essentials`, so
asking the package metadata for "PySide6" said it was missing; the
versions are now read from the modules. And the values of the file are
checked by the same rules the program uses when it reads them (those of
`annotate/settings.py`), so the check never disagrees with what the
program does.

The window adds the keyboard shortcuts (`gui/health_dialog.py`). A first
version guessed, for each action, the mode it works in, and found clashes
that did not exist; Qt does not count an action whose menu is hidden. The
check now follows Qt's own rule: an action counts when it is enabled and
reachable, in a menu shown in the menu bar, a toolbar shown or the window.
It also looks at the shortcuts changed in Settings, against every other
action. On its first run it found a real clash, F5 in Impose (see stage
30).

The tests on GitHub then found a fault of the check itself. To know the OCR
languages chosen it used the function that parses them for OCR, which
raises an error for a language not installed: the very case the check is
there to report. On my computer Latin is installed, so the test passed;
GitHub's computers have only English. The check now splits the list
itself, and the test makes the computer look as if it had only English.

35. Drawing with the graphics card
----------------------------------

The page view is a Qt graphics view, which the processor draws. Qt can give
it an OpenGL surface instead (`QOpenGLWidget` as its viewport), and then the
graphics card moves and scales the pictures of the pages, which makes
scrolling and zooming smoother. It cannot make pages appear sooner: MuPDF
still turns them into pictures on the processor, in the processes that draw
them. So it is a setting, in Settings > Performance, off at first and in
effect from the next start, since the viewport is chosen when the window is
made.

The risk is the driver. On the display the tests use without an X server
(offscreen), the first try gave a view that drew nothing, with a stream of
messages from QPainter. Before using OpenGL the program now makes a small
context of its own and makes it current; where that fails, or the display
has no OpenGL, the view stays as it was, and Check the configuration says
why. With OpenGL the whole view is drawn each time, as partial updates of an
OpenGL surface cost more than they save. I checked it in Xvfb, whose
OpenGL is done in software: a capture of the screen showed the pages as
usual (a capture of the surface itself came out white, which is a matter of
how it is read, not of what is shown).

36. Replacing a file on Windows
-------------------------------

A test of the passwords failed on Windows now and then: the same commit
passed on one run and failed on the next. It protects a file, which the
window opens again, and at once writes over it again. Every write over a
file is made as a new file in the same folder, renamed over the old one
(`os.replace`), so that a failure never leaves half a file. On Windows that
rename fails while another process holds the old file, even for a moment;
here it was probably the processes that draw the pages, which read the
document just opened into memory, and it could as well be the antivirus.
The rename is now tried again, for up to two seconds, on Windows only
(`core/replacing.py`), wherever a document of the user is written over:
saving, passwords, combining, PDF/A and PDF/X, form data, the codes of
redaction. On Linux and macOS a refusal is a real one, and is reported at
once.

37. One box of the page
----------------------

The box of the page was on two toolbars: Page navigation, at the bottom,
and Page and zoom, at the top, which had kept it since it was moved out of
its fixed row above the pages. The same page in two boxes, with two counts,
only took room. The one at the top is gone; the toolbar keeps its object
name, so that it stays where it was put, but it is now called Zoom box and
has the zoom alone. The details of the page that its count gave as a tip
(the label, the size and paper, the orientation) are now the tip of the
count of Page navigation.

38. Light and dark, whatever the desktop
---------------------------------------

The setting of the colours of the interface, light or dark, did nothing on
my own computer. It asked Qt for a scheme of colours, and Qt passes that
request to the desktop's theme; under KDE the theme comes through the
desktop portal, which keeps the colours of the desktop and ignores the
request. Light and Dark now set a whole palette, every role of it,
disabled text included, so that the style has nothing to fill in with the
colours of the other theme. The view behind the pages took its grey from
the palette once, when it was made; it now takes it again whenever the
palette changes. The icons were the other half of the problem: a dark icon
theme on a light palette leaves light icons on light buttons. So the
variant of the desktop's icon theme is chosen too (breeze and breeze-dark,
Papirus-Light and Papirus-Dark), when it is installed. System gives back
the palette and the icons of the desktop.

39. Long documents, faster
--------------------------

Asked whether the graphics card could do more, I measured first, on a
document of 2,000 pages. The drawing was not the problem: the whole view is
painted again in less than a millisecond. What made the window slow with
long documents was Python, run at each step. The zoom is fitted again
whenever the window or a panel changes its size, and the fit looked for the
row of every page by building the list of all the rows again, so that its
time grew with the square of the pages: 300 ms with 2,000 pages, at each
step of a resize. The row of a page is now worked out, not searched for, and
the sizes of the pages are kept when they are laid out instead of being
asked of MuPDF again: the fit takes 7 ms, a step of a resize 15, and two
pages side by side are turned on in 96 ms instead of 690.

Scrolling had the same fault on a smaller scale. At each step, the page in
view (the one under the middle of the window) and the pages to draw were
found by asking every page for its place: 3.3 ms with 2,000 pages, a fifth
of the time a frame has at 60 per second. The tops of the rows are now kept,
in order, when the pages are laid out, and a bisection finds the rows about
the view; only their pages are looked at, and the step takes 0.01 ms. A test
compares the answer with the old one, page by page, with one or two pages in
a row, turned and without gaps.

Laying the pages out, when a document opens or the view changes, cost
133 ms. Three quarters of it was MuPDF loading every page twice to read its
size: once for the size and once more to turn it, if the view is turned. It
is now read once. The rest was items: each page had, from the start, an item
for its rendering and a layer for the tiles of a deep zoom, which a page far
down a long document never uses. They are now made when the page is first
drawn, with their order set by their z values, since they may no longer be
made in order. The layout takes 31 ms, and two pages side by side 37.

What the graphics card can really add is movement. The page pictures are
already drawn; scaling them on the way to a new zoom costs it nothing, and
the processor not much more. So a step of the zoom is now an animation of a
sixth of a second: the transform of the view goes from one scale to the
other, eased, and the sharp pictures are asked for only when it stops, as
before. With the wheel, the point under the pointer is kept under it by
moving the scroll bars after each frame, instead of relying on Qt's anchor,
which only knows the real place of the mouse and would not do for the
keys. A second step asked during the first goes on from where the first
was going, so that three quick turns of the wheel make three steps, not
fewer. Any zoom or jump of the program ends the animation first.

The wheel got the same treatment. A turn of it scrolled three lines at
once; it now glides there in a seventh of a second, and further turns add
to where it is going. Only the wheel of a mouse is animated: a touchpad
sends pixels, already smooth, and goes on to Qt as before, as do Shift and
Ctrl with the wheel. The keys that go a page at a time are left as jumps,
since they are a way of going somewhere, not of scrolling. Both animations
are one setting, in Settings > Performance.

One small cost was left on the window's own thread. MuPDF draws in RGB,
three bytes a pixel, and each page arriving was first copied into a QImage
of that format and then, to be shown, converted into the screen's, four
bytes a pixel: two passes over some 18 MB for a page at 300 %. A single
conversion as the page arrives does both, and the QPixmap is then made from
it for nothing: 1.3 ms instead of 3. I tried drawing straight into the
screen's format with MuPDF, in BGRA, but the gain was a millisecond, the
background came out transparent, and the sharpening and the reading colours
work on RGB; I left it. The thumbnails keep RGB, a quarter smaller, since
many of them are kept at once.

40. Left and Right
-----------------

Left and Right now turn the pages, as in most readers. They are keys of the
view of the pages, not shortcuts of the window: as shortcuts they would be
taken from the list of thumbnails and from the tables, where the arrows move
the current row. They give way to what used them before: with annotations
selected they still move them, a point or ten at a time, and when the zoom
makes the pages wider than the view they still scroll sideways, since
otherwise nothing would reach the sides of the page. With two pages side by
side, they go a pair at a time, like PgUp and PgDown.

41. Things in sight
------------------

Two settings were there but not seen. The check of the configuration was a
button at the foot of the tab General, below the pen, the OCR and where the
settings are kept: in a dialog of ordinary height, one had to scroll to find
it, and nobody does. It is now on the row of OK and Cancel, where every tab
shows it, and in the menu Help, where one looks when something goes wrong.

The other was the tab Colours of the settings. Each colour was a button with
its name and meaning, "Yellow — Important", beside a field that said
"Important" again, so that the colour itself was a small square at the
start of a line of text. The buttons there now show only the colour, as a
wide patch, with the name in the tip; the button keeps its menu of the other
colours.

The third was pyHanko, with the RPM. Fedora does not package it, and the
check told users to run pip; I did, and the check still said it was
missing. The launcher that the RPM installs starts Python with `-s`, as
Fedora's rules want, and `-s` leaves out the user's own packages, which is
exactly where pip puts them; there was nothing a user could install that the
program would see. It now looks there for pyHanko when it is not among the
system's packages, adding that folder at the end of the path, so that
nothing of the system is replaced. The signature tests pass that way with
Fedora's Python and its own cryptography. The hint changed with it: for the
RPM, `python3 -m pip install --user pyhanko`, not the extra of a package
that pip does not know.

Last, the word index got a button. It had been only in the menu Edit since
it came from pdf-word-finder; it now sits on the toolbar Find, beside the
quick find box, with an icon of the program's own: a list of terms with
their pages in blue, which shows on a light toolbar and on a dark one, and a
magnifier. Its name is one no icon theme has, so the desktop's theme cannot
put another in its place.

42. A quicker start
------------------

I measured where the start went, without a document: about a third of a
second before the window could be shown, half of it loading modules and the
rest building the window. Much of that building was for things a user may
never open. The workspace of Impose, with a form for each of its commands and
the parser of its command line, was made at every start, and pikepdf was
loaded for it; it is now made the first time the mode is entered, and until
then its menu waits in the menu bar, empty, where only that mode shows it.
The window also ran two programs before it appeared: tesseract, to know
where its languages are, and Ghostscript, to know whether PDF/A and PDF/X can
be made. Tesseract is now asked in another thread as soon as the program
starts, while Python loads the rest, and Ghostscript only when the menu Save
as opens. The names of the languages of the interface were found by parsing
each file of translations whole, three times; only its first element is read
now. The start went from about 330 to 240 milliseconds.

Opening a document had its own cost. To list the links with the other
annotations, the program asked PyMuPDF for the links of each page, and
PyMuPDF, to say which object each link is, lists the annotations of the page
again for every link: on a page with a hundred links, ten thousand steps.
The links are now read from their own objects, their address or the page
they go to, and the named destinations are resolved only if a link uses
one. On the manual of the program, with 590 links, reading the annotations
went from 55 to 18 milliseconds. I compared the old reading with the new on
every PDF of my machine, 21 files with more than twelve thousand links. They
gave the same, except a few links whose addresses PyMuPDF does not take as
web addresses (`file://…`, or written oddly): these showed nothing, and now
show the address.

43. A new version, asked for
----------------------------

The menu Help has an item to check for a new version. It asks GitHub for the
latest release, only when the item is chosen: a program that edits private
documents should not call anywhere by itself, and the question carries
nothing but the name of the program. The answer is compared with the
version running, as numbers (1.8.10 is newer than 1.8.9, which as text it
is not), and the question waits in another thread, behind a dialog that can
cancel it, so that a slow network does not freeze the window.

Saying that a new version exists is the easy part; what helps is saying how
to install it, and that depends on how this copy came. The program looks at
where it runs from: under /opt/py-pdftools it is the Debian package, with
APPIMAGE set it is the AppImage, under /usr/lib it is the RPM (not
/usr/local, where pip puts what root installs), in a folder py-pdftools/venv
it was made by the installers, and in a clone with its pyproject.toml it is
the source. Each gets its own instruction, with the name of the file to
download where there is one.

44. Options, as on Linux
------------------------

The first time the installer for Windows was run by someone other than the
tests, it was run with `--uninstall`, as install.sh is, and it answered that
py-pdftools needs Python 3.14, which was installed. PowerShell knows options
only by a single dash; a word it does not know is given to the first
parameter that takes one by its position, and the first one was the Python
to use. The script then tried to run a program called `--uninstall`. The
parameters are no longer taken by position. The words left over are read
by the script itself: `--uninstall`, `--desktop`, `--python` and `--help`
do what their PowerShell forms do, and any other word is said to be an
unknown option, by its name. A Python given and not usable is now named as
such, instead of being reported as Python missing. The tests on GitHub's
Windows now uninstall with `--uninstall`, and give the installer the same
misspelt option, to see that it says so.

45. The toolbars, as I use them
-------------------------------

After some weeks with the program, my own toolbars had settled, and I made
them the ones it starts with. The icons are small (16 points), the bar of
the modes too: it showed the name of each mode beside its icon, which made
it as long as half the row, and the icons are told apart easily; the tip of
each button says the name of the mode, its key and what it is for. Page
navigation moved from the bottom of the window to the row of the toolbars
of every mode, between Navigation and Zoom, where the eye already is. Print
left the toolbar File: it is in the menu, with Ctrl+P, and nobody prints
often enough to want a button. A toolbar that was moved or changed keeps
its place and its buttons, since those are saved; only a new configuration
starts with these. The pictures of the manuals were made again.

46. Toolbars left behind
------------------------

Closing the window left one of my toolbars on the screen, alone, with an
icon of its own in the taskbar. It was the toolbar OCR, which I had dragged
out of the window at some point; floating, a toolbar is a small window of
its own. A window of Qt hides its floating toolbars and panels when it is
hidden, but only when it is a window itself, and with tabs on, mine are not:
each document's window is a widget inside the window of tabs. So the bar
stayed when the window of tabs was closed, and also when another tab came
to the front, showing tools for a document that was not in view. The window
of each document now hides its floating parts when it is hidden as a tab,
and shows them again when it comes back; the place saved for the next time
is taken before, so the bar still opens floating where it was.

The test of this cost me a release. All the tests passed, here and on
GitHub, and then Python crashed when it ended, on Linux, macOS and Windows,
and in the build of the RPM on Copr, so 1.8.13 never reached Fedora. Here
it did not happen with uv, only with the program installed as the
installers install it, which is how GitHub runs the tests. The cause was in
the test, not in the program: it used the window of a fixture, shown first
as a window of its own and then put in a tab, and the offscreen display of
the tests crashed when PySide destroyed that window at the end. I had first
blamed the panel left floating, and then the window's hideEvent, and
changed both for nothing; what found it was installing the program as
GitHub does and cutting the test down, step by step. The test now makes
its windows as tabs from the start.

47. Windows and macOS, each in its own way
------------------------------------------

Running in the background used Qt's pieces only, the tray icon and a local
socket, and these work on the three systems. What was not the same was the
way each system starts a program and gives it its documents. On Windows,
the start with the session was a .cmd file in the folder Startup, which
showed a console for a moment at every login; it is now a value in the key
Run of the user's registry, which starts the window directly, and the .cmd
of an older version is removed. The tests use a key of their own, and a
small registry made in the test checks the same code on Linux.

macOS needed more. The application made by the installer did not say that
it opens PDFs, so the Finder never offered it; now its Info.plist declares
them, and the installer registers it. And macOS does not start a second
copy to hand a document over, as the others do: it sends the document, as
an event, to the program already running, which ignored it. The program now
listens for these events, and also for the click on the icon of the Dock,
which opens a window if none is on the screen; an activation in the first
two seconds after a start with the session is the start's own, and opens
nothing. The tray icon, in colour, looked out of place in the menu bar,
where the icons are black and the system colours them; there is now one
drawn for it. I could test the events in the tests, but not the Finder
itself, which needs a real Mac.

48. One file of configuration
-----------------------------

There were two files in the folder of configuration: config.toml, with the
settings, and py-pdftools.conf, where Qt's QSettings kept what the window
remembers of itself, its size, the arrangement of each mode, the toolbars,
the recent documents. Two files for one program is one too many, and on
Windows and macOS the second one was not even a file (the registry, a
.plist). So the window's memory went into config.toml too, after the
settings, in the tables [window] and [impose]. A small class takes the
place of QSettings, with the few methods the program used, and gives the
values back as QSettings gave them, with booleans as text and the states of
Qt's widgets as bytes, here written in base64, so that the rest of the code
did not change. The writer of config.toml kept only the table of the
settings and lost every other one, a known gap with a comment of its own;
now it writes all the tables. What QSettings had is moved at the first
start, and its file removed, but only for the user's own configuration:
with another folder of configuration, as in the tests, QSettings belongs to
the user and is not touched. The spare window used to compare the whole
file to see if the settings had changed; now it compares only the
settings, or every move of the window would have made it useless.

49. Names, as others say them
-----------------------------

Many names of the menus were written as I would say them in Spanish:
"Fit the width", "The thumbnails of the pages", "Check the signatures",
"Make links of the addresses in the text". They were clear, but longer than
needed, and not the words a user of other PDF programs looks for. I compared
them with the names of PDFCraft, item by item, and changed about ninety of
them, in English and in Spanish: "Fit width", "Page thumbnails", "Validate
signatures", "Create links from web addresses", "Mark for redaction" for the
tool that only marks, "Redaction marks" for the panel that was called
"Boxes". Where the same thing had two names, as Insert from a PDF and Insert
pages of a PDF before these, it now has one. A dialog keeps the name of the
item that opens it. Some names stayed: Foliate, the name of a mode, and
"tabbar", as one word. The texts of the interface are their own keys in the
file of the Spanish translation, so each change went there too, and the
pictures of the manuals were made again.

50. A list of languages to download
-----------------------------------

OCR > Languages could already download the more accurate models of
Tesseract, but only of the rows chosen in the table, and a choice of
several rows, with Ctrl and the mouse, is easy to lose when the table is
filtered to find the next language. Each language now has a box. The
languages ticked make a list, which stays while the table is filtered and
is shown under it, by name, and Download takes them one after another, in
the order they were ticked. A model is about a dozen megabytes, so a list of
several takes a while, and the connection may fail on one: that one stays
in the list, the others are downloaded, and what failed is said at the end.
Stop keeps in the list what was not yet downloaded.

51. Deeper zoom
---------------

The zoom stopped at 1600 %, and other viewers go to 10000 %, which is useful
for a detail of a map or of a scanned manuscript. The limit was a number in
two places, and it is now in one. The real question was the drawing: at
10000 % a page of A4 would be about sixty thousand pixels wide. But the deep
zoom was already drawn in tiles, only the part in view at the full scale,
over the whole page drawn small, so the limit could go up without more
memory: at 10000 % the window shows a handful of tiles, and the process
stays near the 200 MB it uses at 1600 %. The scroll bars, which count in
whole pixels, stay far from their limit even for a long document. The box
of the zoom offers 3200, 6400 and 10000 % too.

52. Every release signed
------------------------

Only the RPM was signed, and only when the release was asked for it; the
wheel, the source, the AppImage and the Debian package went out with
nothing to show where they came from, and so did the tag. Now the RPM is
always made, and a release signs everything with the same key: a detached
signature for each file, a list of their SHA-256 sums with its own
signature, and the tag, signed by git. A signature nobody checks proves
little, so the release checks each one before publishing, the way a user
would, in a keyring of its own that holds only the public key published
with the files; the build of the RPM already did the same for the RPM. A
file changed after signing, or a published key that is not the one that
signed, stops the release. The tests sign with a key made for them, in a
folder of their own, never with mine.

53. Toolbars that stay together
-------------------------------

Moving a toolbar was clumsy, and a toolbar moved along its row left an
empty space behind. Qt keeps the place where a toolbar is let go, and
stretches the toolbar before it up to there, so the space was in fact a
toolbar too wide, and the ones after it were squeezed. Now, when a toolbar
is let go, the toolbars of each row are put again side by side from its
start, in their order, each in the row it was in; this is also done when a
mode brings back its arrangement, which may keep the spaces of an older
drag, and when the size of the icons changes. A toolbar hidden in that row
(of another mode) keeps its row. Where an empty space is wanted, a spacer
can be added in Customize the toolbars, beside the separator, as KDE's
toolbars have one. The handles, by which a toolbar is dragged, are wider
too: Fusion draws them nine pixels wide, which is hard to take hold of.

I was asked to arrange the toolbars as Okular does. Okular's toolbars come
from KDE's own library, which has no binding for PySide6, so I took from
it what could be done here: the handle, the spacer, the lock and the menu of
the right click; and I left out dragging a toolbar by any empty part of it,
which I had tried, since KDE's style uses that part to drag the whole
window.

54. Okular's keys
-----------------

I was then asked to give the program the keys of Okular where they do the
same thing, beginning with F7 for the thumbnails, which had F3. I read
Okular's sources for its defaults and took the ones that match an action
here and take no key from another: F7 for the panel of the thumbnails (in
Okular it shows its sidebar, where they are); F3 and Shift+F3 for the next
and the previous place of the quick find, which is what F3 does in KDE's
programs, and which puts the cursor in the box while it is empty; / for the
quick find, as Okular's find bar; Ctrl+Shift+P for the presentation, beside
F11; and, in it, B for a black screen, which any other key takes away. The
old keys stay where Okular has none of its own. Others I left as they were,
because here they belong to something else: Ctrl+G groups annotations
(Okular goes to a page with it), Ctrl+0 fits the page (Okular shows the
actual size) and Ctrl+1 to Ctrl+6 choose the modes (in Okular, the tools of
the mouse).

55. More from Okular
--------------------

Then came the rest of what Okular has and this program lacked, one piece
at a time. First the bookmarks: Ctrl+B adds one at the place shown, as
KDE's programs add a bookmark, and View > Go to has the next and the
previous bookmark, in the order of the pages rather than of the tree. Near
the end of a document the view cannot always scroll as far as a bookmark's
place, so the next bookmark was found again and again; now it counts from
the last bookmark reached while the view has not moved. Ctrl+B is also
bold in a text box being written, so the box claims Ctrl+B, Ctrl+I and
Ctrl+U for itself before the window sees them.

Then the tabs. Ctrl+Shift+T opens again the last tab closed, at the page
where it was left (the program keeps the last twenty, and skips a file that
is no longer there), and Alt+Shift+1 to Alt+Shift+9 go to a tab, the ninth
being always the last, as in Okular. These nine keys are in no menu: each
window gives them to its tab, like its other keys.

Ctrl+Shift+C copies the text selected without its line breaks, which is
what one wants when quoting from a PDF: the lines are joined with spaces,
and a word cut by a hyphen at the end of a line is joined again when the
next line goes on in lower case. Before a capital the hyphen stays, since
"Anglo-" and "Saxon" make "Anglo-Saxon", not "AngloSaxon".

The tool Magnifier (Shift+Z; Okular's Ctrl+6 chooses a mode here) is in
every mode, beside Zoom to area (`gui/magnifier.py`). While the mouse
button is held down on a page, a round lens follows the pointer and shows
that part of the page three times nearer than the view. It is not the
picture on the screen made bigger, which would be blurred: only that piece
of the page is drawn again, at the lens's scale, in the reading colours,
and turned as the view turns the pages; beyond the edge of the page the
lens is grey. The view and its zoom do not change.

Last, View > Page layout > Trim margins, Okular's Trim View: each page shows
only its inked part, so that a page fitted to the window shows its text
larger. Finding the ink of every page would mean drawing every page of a
long document, so the part is found on a dozen pages spread through it
(with the page asked for, and leaving out the blank ones), and the same
part is shown on all the pages of that size; this also keeps the text from
jumping from page to page. A page item keeps the coordinates of the whole
page, and only its rectangle becomes the part shown, which clips what is
drawn on it: the annotations, the rendering and its tiles stay where they
were on the page, and nothing that works on the page had to change.

56. A panel of search results
-----------------------------

The quick find goes through the places of a text one at a time, which is
slow when one wants to see them all. View > Panels > Search results (F8,
`gui/results.py`) lists every place, each with its page label and some
words around it, the text found in bold, and goes to each with a click,
Enter or the arrows. It uses the same search as the quick find and the
dialog (`annotate/search.py`), without minding capitals or accents, or
matching case or whole words. When it opens it takes the text of the quick
find, and Tools > Find all opens it with that text. Qt's lists do not draw
bold inside a cell, so a small delegate draws the context as HTML, in the
colours of the row. In a narrow panel the found text fell out of view, so
only a few words before it are kept, after an ellipsis. The list is emptied
when the document changes, since its places may be gone.

57. A command palette
---------------------

The menus are deep now, with submenus in File, Edit and View, and a command
can be hard to find. Help > Find a command (Ctrl+Alt+I, the key of KDE's
command bar; `gui/palette.py`) opens a box over the window, with a list of
every command of the menus that can be used at that moment, each with its
path in them and its key. Any word of the path finds it, in any order,
without minding capitals or accents, and those whose own name begins with
the first word come first. The menus that are filled only when they open
are filled for it. Some commands are on a toolbar only (the modes, Hand,
Zoom to area, the Magnifier), so the toolbars shown are read too. The list
shows the icon of each command, and an empty one where there is none,
since otherwise the names did not begin in one column. The command runs
after the palette has closed, so that a dialog it opens is not under it.

58. Comparing what is seen
--------------------------

Compare with another version compares words. Two printings of a book, or a
plan and its revision, can differ in what has no words: a picture, a line,
where a block stands. File > Compare > Compare visually (`pages/visual.py`,
`gui/visualcompare.py`) shows this document, as saved, and another PDF
page by page. Each pair of pages is drawn in grey at 72 dpi on sheets of
the same size, and the pixels that differ are looked for. There is no
numpy here, so the rows are compared as whole byte strings, and only a row
that differs is looked into: the two rows, reduced to a few levels of grey
so that the smoothing of edges does not count, are made into integers and
XOR-ed, and a regular expression finds the runs of bytes that are not
zero; all of it runs in C, about three milliseconds a page. The differing
pixels go into cells of six pixels, and neighbouring cells become one
rectangle, which is framed on both pages, side by side. The overlay draws
this document with its black turned red and the other with it turned blue
(PyMuPDF's tinting), multiplied one over the other, so that what both have
is black. The pages that differ are looked for only when Next difference
asks for them, so a long document opens at once. The password loop that
Compare with another version had was made a method of its own, for both.

59. Accessibility
-----------------

Last, the window was made easier to use without the mouse and with a screen
reader (`gui/access.py`). A screen reader says the name of a field or a
list, and most of them had none: a test now looks at every field, list and
view of the window, in every mode, and fails on one without a name. Rather
than naming the eighty or so by hand, those without one take it from their
placeholder text, or from the first clause of their tooltip, or from the
label beside them in their layout (the row of a form, the cell to the left
in a grid, with the title of their group); a field wrapped in a widget of
its own, as in Impose, takes its wrapper's. The pages, the lists and the
trees with none of these got names of their own. This runs when the window
opens and when a mode is chosen, since some panels are made only then. A
combo box's popup list is a window of its own, and its layout could vanish
under PySide while it was read, so it is left out, and named by its box.

View > Next panel (Ctrl+F6) and Previous panel (Ctrl+Shift+F6) take the
keyboard from the thumbnails to the pages and to each panel shown, from left
to right, going round, and the status bar says where it went.

Settings > Appearance > Theme has a High contrast theme: white on black,
yellow for what is chosen, cyan links. The palette alone was not enough,
since some styles draw the frames of the fields in colours close to the
background, so this theme adds a short style sheet: a white border around
each field and list, and a thicker yellow one around the one with the
focus. With that style sheet set, the program crashed now and then as it
ended, when Qt destroyed it after the application; it is now removed when
the program is about to quit, and the crash, six times in eight before, did
not come back in eight tries.

60. A panel of attached files
-----------------------------

A PDF can carry files: attached to the whole document (its
`/EmbeddedFiles`) or to a page, as an annotation. The program showed the
second kind, as annotations, and nothing of the first. View > Panels >
Attached files (F9, `gui/attachments.py`) lists both, the document's first,
each with its size, where it is and its description, and opens a file with
the desktop's program for it (a copy in a folder of its own), saves those
chosen (several into a folder, a number added to a name already there, so
nothing is overwritten), attaches files to the document, and removes those
chosen. Adding and removing go through the same steps as any change of the
document, so they are undone with Ctrl+Z; a name the document already has
gets a number, since it cannot hold two the same. PyMuPDF gives a file's
name as its description when it has none, which only repeated the name, so
that is left out. The list is filled only while the panel is shown, and
again when the annotations change, since those of the pages are annotations.

61. A page sorter
-----------------

The thumbnails are a narrow strip, good for going to a page and poor for
putting three hundred of them in order. View > Page sorter shows every page
in a grid of large thumbnails, in a dialog that fills most of the window,
where the pages are dragged to their new places, several at once, and
turned, duplicated or deleted. Nothing happens to the document while the
dialog is open: it keeps its own order of the pages, and OK makes all of it
as one operation (arrange.Sort: the new order, pages left out deleted, then
the turns by the new places), one step that Undo takes back. The operation
has to know how many pages the document had, since a page left out is a
page deleted, and the labels must then follow their pages. A grid of a
long book would take a while to draw, so a thumbnail is drawn only when it
comes into view, one at each turn of the event loop.

62. A menu Tools
----------------

The utilities that work on the document as a whole had been put wherever
there was room: the word index in Edit, the page sorter in View, the
comparisons in File, and File was about to pass the sixteen items a test
allows it. They are now in a menu of their own, Tools, which every mode
shows, between View and Settings, as KDE's programs have one. The menu that
the mode Annotate already called Tools, which holds the tools of
annotation, is called Annotate now, as the other modes name their menus
after themselves. Each action is in one menu only: the menus are filled in
order, and what Tools takes is not put back at the end of the menu where
it was made.

63. Steps on several files
--------------------------

Headers, footers and watermarks could already be put on several files at
once, but a folder of scans usually needs more: its text read, its pages
numbered, a smaller size, PDF/A. Tools > Run steps on several files does
any of these, in the order chosen, on each file of a list. Each step is a
command of the command line, the same that was tested by itself, run in the
program on a temporary file and writing the next one, so the dialog adds no
second way of doing what the commands do; the last file goes to the folder
chosen, with an ending after its name, never over the original nor over a
file already there. A file that fails stops only itself, and the message
names it rather than the temporary file that failed. The work runs in a
thread, which can be stopped between two steps, and the steps chosen, with
their settings, are kept under a name, in recipes.json beside the settings.

64. A panel of the history
--------------------------

Undo went back through everything done to a document, but blindly: one
step at a time, with no way to see what the next step would undo. The
panel History lists every step since the document was opened, with the
one where it is now in bold and those that Redo can bring back below it,
and a click on a step undoes or redoes up to there. The history kept no
description of its steps, and I did not want a second list to keep in step
with it everywhere it is changed. A change of the document itself already
had its message, for the status bar, which its state now keeps (and carries
from undo to redo and back). A change of the annotations is described by
comparing it with the state after it: a change makes a new list that holds
the same objects as before but those it changed, so comparing by identity
tells what was added, deleted or changed, quickly, even with thousands of
annotations; one changed is told from one deleted and another added by its
kind and the time it was made.

65. Stamps of one's own
-----------------------

The Stamp tool had the standard stamps and one made of a text, but an
office or a department usually has its own seal, or a logo, and wants to
put that. A stamp with a picture and no standard name was already one the
program could read, show and write, so the new stamps needed no change of
the annotations: only a library of pictures (the folder stamps of the
settings, with each one's size in points in stamps.json) and a menu to
choose, add and remove them. A picture is taken to be printed at 150 dpi,
and made narrower if it would be very wide. A page of a PDF is better: it
is drawn on a transparent background, and only what is painted on it is
taken. My first try measured that with the boxes the page reports for
what it draws, but the box of a curve includes its control points, and a
circle of 120 points came out as 200; it is now measured on the page
itself, drawn at 72 dpi, by the rows and columns that are not
transparent. A stamp removed from the library while it is the one chosen
gives way to a standard one, and the window says why.

66. Finding as you type
-----------------------

The quick find box searched only when Enter was pressed, and showed one
place at a time. I added a toolbar, always at the bottom of the window,
that searches at every letter, highlights every place found, and keeps the
last texts searched; it has its own options for capitals and accents, and
two buttons that take its text to the other searches, which stay as they
were. It had to be very fast, and the search that the dialogs use was not:
in a document of a thousand dense pages it took almost a second for each
search, even with the text of the pages already read, because it took
the accents off every character again each time, and reading the pages the
first time took nineteen seconds. Measuring showed where: MuPDF gives the
characters of a page with their boxes in less than a millisecond, and the
other fifteen were spent in Python, turning a rectangle for each character
as the page is shown. So the bar has an index of its own
(annotate/textindex.py). It reads each page once, following the same rules
(a word cut with a hyphen at the end of a line is one word), keeps the
boxes as plain numbers, unturned, and keeps the text also without accents
and in lower case; a search is then only a search of a string. A place
found is only its page and where it starts and ends: its rectangles are
worked out when it is shown, and only the pages in view are highlighted.
When the text typed goes on from the one before, only the pages where that
one was are searched again. The pages are read ahead, a few at a time,
while the bar is open. Now reading the thousand pages takes a second and a
half, and a search a few milliseconds; a test checks that the index finds
exactly what the old search finds, with and without capitals and accents,
also on turned pages.

67. The find bar, alone and instantaneous
-----------------------------------------

Used on real documents, the bar was not what it should be, and the
complaint was right on both points. It sat above the status bar, and it
should be alone at the bottom of the window; Qt always keeps the status
bar last, below every toolbar, so while the bar is open the status bar is
hidden and its messages are shown at the right end of the bar. And it
took time before it showed anything: on a document whose text was not
read yet, each search read every page before it counted as done, and a
letter typed meanwhile started it all again. Now a search goes forward
from the page shown and stops at the first place it finds, which is shown
at once; Next and Previous search on from there in the same way. Counting
the other places, for "3 of 41" and for the highlights, is done
afterwards, in slices of a few milliseconds while the program is idle,
and the reading ahead too. On a thousand pages not read yet, the first
place of a text that is there is shown in a few milliseconds, having read
one page. A text that is not there still has to read every page to know
it, two seconds the first time, and the bar says meanwhile how far it has
got.

68. A menu Find
---------------

The searches had ended up in three places: Find and highlight, the quick
find and its next and previous place were in the menu of the mode
Annotate, which is shown only in that mode, so in the other modes they
had no menu at all, only their keys; Find all was in Tools, and Find as
you type in Edit. They are now together in a menu Find, after Edit, in
every mode; each is in that menu only, as with Tools.

69. Finding, again: from the top, and two searches only
-------------------------------------------------------

Used a while, the bar at the bottom was still not right: I wanted it
to come down from the top when called, as the find box of a code editor
does. It is now a small panel over the top right corner of the pages, which
slides down when called and slides up when closed (a QPropertyAnimation of
its position, of 160 milliseconds), and follows that corner when the window
changes size or the scroll bar comes or goes. Its options are two buttons,
Aa and á, and the rest went into a small menu. The status bar stays where
it was. And there were three searches where two were enough: the quick find
box on the toolbar did less than the panel. So it went, with its module;
Ctrl+F, the key every program gives to finding, and the slash, as in
Okular, now bring down the panel, and F3 and Shift+F3 go through its
places, while the search with every option, Find and highlight, has
Ctrl+Shift+F.

70. The toolbars, by kinds of work
----------------------------------

The toolbars had grown one button at a time, and their order no longer
said much: the word index sat beside the search box, and the tools that
choose what the mouse does (Select text, Hand, Zoom to area, Magnifier)
were in Navigation, with Back and Forward. They are now in one row by kinds
of work: File; Edit; Mouse tools; Navigation, only Back and Forward, beside
Page navigation; Zoom and its box; Find, with the dialog and Find as you
type; and Tools, as the menu Tools, with the page sorter (with an icon of
its own) and the word index. The new order had to reach those who already
had their windows arranged: Qt keeps the place of each toolbar, so a
change of the defaults alone would change nothing for them. Once, the first
time the new version starts, each arrangement kept (the window's, and that
of each mode) is opened, its toolbars at the top are put in the new order,
and it is kept again; the toolbars moved to a side and the panels stay
where they were.

71. Resetting the toolbars
--------------------------

Customize the toolbars could bring one toolbar's buttons back to how they
were at first, but not everything at once, and not their places. Reset
the toolbars does it all, after asking: the buttons of every toolbar, the
toolbars of one's own removed, their looks, and their places, in the
program's order, in the arrangement kept for each mode, which is opened
and kept again as when the order changed (stage 70). The panels are left
where they are; a reset of the toolbars has no business with them.

72. Apply, in Settings
----------------------

The window Settings had only OK and Cancel, so seeing a change in effect
meant closing it and opening it again. It now has Apply too, as in KDE
Plasma: off until something changes in any of its pages (every check box,
list, field, number, key and colour of the dialog turns it on), it puts the
changes in effect and leaves the window open, and Cancel afterwards keeps
what was applied. OK and Apply do the same work, which was moved out of
accept() into a method of its own. The one exception is the language: a
new one makes every window of the program again, which cannot be done with
the dialog still open on one of them, so it comes when the dialog closes,
whichever button closes it.

73. The tests at once
---------------------

The tests had grown to over seven hundred, and ran in more than a minute,
one after the other, while the computer has many processors. As in
py-words, tools/test.py runs each file of tests in a pytest process of its
own, as many at once as there are processors, the slowest first, so that
the suite takes about as long as its slowest file: some twenty seconds.
Each test already had a configuration folder of its own, and each process
its own virtual display; each process also needs its own home folder, its
own temporary folder of pytest, which would otherwise be cleaned by
another, and its own folder for the socket of the program in the
background. One file looked as if it had run no tests: Qt wrote a line
after pytest's summary, and the runner read the last line; it now reads
the summary, wherever it is. The release runs the tests this way too; the
%check of the RPM still runs them one after the other.

74. Signing, said plainly
-------------------------

The dialog to sign digitally asked first for a "Digital ID" (the path of a
file) and its password, then for a reason, a place, a contact, where the
signature goes, certifying, locking and a timestamp server, all at once;
someone who had never had a digital ID could not tell what to do, and the
way to make one was another item of the menu. It now goes in three steps,
said plainly. The first is the digital ID: without one, the dialog says
what it is and offers to create it there, or to use one already had; with
one, it says whose it is and until when it is valid, read from the
certificate saved beside it, so no password is needed for that, and the
password is checked as it is typed (a check mark, or "wrong password"), so
the button to sign is on only when signing can work. The second is where
the signature appears, as three choices in words; the third, why one
signs. The rest went under More options. The dialog to create an ID marks
what is optional and says what the two files it makes are for.

75. A signature from a picture
------------------------------

The handwritten signature could only be drawn in the program, with a pen or
the mouse, and many people already have theirs scanned, or can photograph
it. The dialog My signature can now take a picture. A photo of a signature
is mostly paper, and paper is never quite white; put on a page as it is, it
would be a grey box with a signature in it. So the paper is made
transparent: each pixel becomes as transparent as it is light, all of it
paper above a certain grey, all of it ink below a darker one, and the edges
of the strokes in between stay soft. MuPDF's pixmaps do this with a table of
256 values applied to all the pixels at once, in a few tens of milliseconds,
and the picture is then cut to the rows and columns that have ink. My first
version took those two greys as fixed, a light one and a dark one, and a
photo taken under a lamp, its paper grey and bluish, came out as a blue-grey
box: none of its paper was light enough. Now they are measured in each
picture: most of a picture of a signature is paper, so the median grey is
the paper's, and the two thresholds are set below it; and only what is
clearly dark counts when the picture is cut, so that a few faint specks of
the paper do not widen it. A picture that was transparent already came out
as its negative: under its transparent pixels it kept black, which is not
seen until the transparency is taken away; it is now put on white first, as
a page would show it. And the signature can be any size: a box dragged with
the tool sets its width, and My signature the width of a click, in
centimetres. The Signature tool puts the drawing or the picture, whichever
was chosen last; the picture goes as an image stamp, which the program
already knew how to read and write.

76. The picture in a digital signature
--------------------------------------

A visible digital signature showed only text, framed: the signer, the time
and the reason. Many people expect to see their signature there, as on
paper, so the picture of My signature can now go in it. pyHanko, which
makes the signatures, draws their look with a style that takes a
background picture; the picture fills the box above, on no background and
with no frame, and the text goes small under it, with room enough for its
lines so that the lowest stroke of the signature is not crossed. The
picture is the same as the Signature tool's, kept once; the dialog to sign
offers to choose one when there is none.

77. Several signatures
----------------------

One signature was not enough: people sign some papers in full and initial
others, and a scanned signature and a drawn one may both be useful. My
signature became My signatures, a list: each one has a name, is drawn or
comes from a picture, and has its own width on the page; the one selected
when the dialog is closed is the one the Signature tool puts, and the
right click on the tool lists them all, to choose another without opening
the dialog. A digital signature can show any of them, chosen in its
dialog; a drawn one is painted into a picture first, with the same curves
it has on the page. The list goes in the configuration, and the pictures
in a folder of their own, one file for each, so that deleting a signature
deletes its picture. The one signature of the earlier versions goes into
the list the first time, and is left where it was, for an older version
to find. That first time also brought out a problem. A picture kept before
the fix of the transparent PNGs was kept as its negative, and signing
reused it as it was; such a picture, mostly dark and opaque where the
paper should be, is not taken, and the program asks for the picture
again. The dialog also made the tests crash at exit: a button connected to
a lambda that held the dialog freed it a second time when Qt let go of
the connections, and the buttons are connected to methods now. A box
dragged with the Signature tool sets the width of the signature, but
nothing was seen while it was dragged; it shows now as a frame of dashes,
as the one that selects.

78. The key of the command palette
----------------------------------

Find a command had Ctrl+Alt+I, the key of KDE's command bar; for those who
come from VS Code, the key is Ctrl+Shift+P, and they press it without
thinking. It was the second key of Full screen, taken with Okular's keys;
it opens Find a command now, which keeps Ctrl+Alt+I too, and Full screen
keeps F11.

79. Every search as quick as the find bar
-----------------------------------------

Measured on a document of a thousand pages, almost everything took less than
a tenth of a second, and Find all took nearly half a minute, with the window
still. A profile showed why: nine tenths of the time went into reading the
text of the pages, where each character became a rectangle turned as the
page is shown, two million of them; the same fault the find bar had (stage
66), which its index had avoided only for itself. Find and highlight, Find
and redact's search for words and Find all still went through the old
reader. Now find_text reads the pages as the index does, keeps the text also
without accents, turns only the boxes of what it finds, and gives exactly
the same places, as a test checks against the old way on turned pages and
with every option. And the window keeps one index for the document shown,
which all the searches share: a page read by one is read for all. Find all
on a thousand pages takes now under two seconds the first time, and a tenth
of a second after. Find all also stopped freezing the window: it puts the
places of each page in its list as soon as that page is searched (the first
ones show within a fifth of a second), a new search or the panel closed
stops the one running (before, a second search could start inside the first,
which then wrote its stale list over it), and the panel reads the pages
ahead while it is open. The same measure found the mode OCR slow to open,
almost half a second on a thousand pages: to tell which pages are scans
without text it read the text of every page. It now looks first for images,
which is cheap, and reads the text only of the pages that have some; a book
made of text opens the mode in a twentieth of a second.

80. Starting without the tray
-----------------------------

To try a version from the source code I had to quit the one installed
first, every time: with Keep running in the background on, a new start
gives its files to the program already running and ends, so the source
code never ran, and the window I saw was the old one; that is how a fixed
picture of a signature seemed still wrong. py-pdftools-gui --no-tray starts
a program of its own that time, whatever the setting says: it does not give
its files to the program running, does not go into the background, and ends
with its last window. The setting is left as it is.

81. An APT repository
---------------------

On Fedora, Copr brings each new version with `dnf upgrade`; on Debian and
Ubuntu, the `.deb` of each release had to be downloaded by hand. A
Launchpad PPA, the usual answer there, builds only from source packages,
without internet, and this package carries its own Python, made from the
AppImage. So I made a repository of the packages already built and signed,
for all my programs that have one: github.com/nivaca/apt, a project of its
own. It is a flat APT repository whose files are those of a release on
GitHub, since page sites take no file over 100 MB and this package has
161. The release script now adds the new `.deb` to it, with that project's
tool, which signs the index with the same key and checks it before
uploading (--no-apt leaves it out). Tried in containers of Ubuntu 24.04 and
26.04, `apt install py-pdftools` installed it and it ran.

82. Tools in groups, and comments that show
-------------------------------------------

The menu Annotate had grown into a column of more than thirty tools. It is
now in submenus, the same groups as the toolbars, with their names and
icons; each tool keeps its key. And a comment written on a box, a line or
a highlight could only be found by pointing at the annotation, with
nothing to say it was there. Such an annotation now has a small speech
balloon beside its top right corner, in its colour. I first drew it with
the annotation, at a fixed size on the screen, but an item is repainted
only within its bounds, given in points of the page, and at a small zoom
the balloon went out of them; enlarging the bounds would have made the
tooltip of the comment appear far from the annotation. So it is an item of
its own, which ignores the zoom of the view and carries the same tooltip.

83. Annotations on pages larger than paper
------------------------------------------

On some PDFs the comments came out minuscule. Their pages were much
larger than paper: a scan put in the PDF at one point to the pixel, so
that a page scanned at 300 dots per inch measures 2480 by 3508 points,
over a metre; a text box of 12 points is a speck on it. The program now
measures each page against a Letter page, and on one at least one and a
half times as large in both directions (no paper is: A3 and tabloid stay
as they are) it makes new annotations larger in proportion, about four
times for that scan: their font, their lines, the size of a text box, a
callout, a check mark, a stamp or a signature made with a click. The
sizes kept in the settings stay the same.

That was not enough for notes, the first thing tried on such a page. The
text of a note is not drawn on the page; it is written in a field beside
its icon, and that field had a fixed size and a font of 10 points of the
page. Now it grows with the page as the rest, and is never smaller on the
screen than at a zoom of 100 %, on any page. The icon was a worse problem:
MuPDF gives a note's icon 16 points, whatever is asked (changing its
rectangle crashed it), and with a whole scan in view 16 points are two
pixels. So the canvas draws the icons of notes and attachments at no less
than 16 pixels, from their corner, and a click finds them there; the PDF
keeps them as they are, as other readers draw them at a fixed size too.

84. Pages measured in larger units
----------------------------------

Looking at how another free PDF program sizes its comments, I thought of
the pages of large format that declare a unit larger than a point (a
`/UserUnit` of 4, say, so that their numbers stay small), and tried one.
MuPDF gives the places on such a page in points, its real size, so the
measure of large pages already saw it as it is. But it writes and reads
the size of a font and the width of a line as they are, in the page's
units: a text of 48 points came out four times as tall, and a line of 8
points 32 pixels thick. Now the program converts them where annotations
are written and read, and inside it every size is in points. The check
after a change compares in the page's units, as it reads there.

The same reading showed that that program writes notes and attachments
with two flags of PDF, NoZoom and NoRotate, which ask a reader to draw
their icon at one size and upright, whatever the zoom or the turn of the
page. Ours now have them too, so that other readers show their icons as
the canvas does; and the canvas, which had only kept them from shrinking
below 16 pixels, now draws them at 16 pixels at every zoom, as the flag
asks, so that zooming in on a page no longer makes a note's icon cover
the text under it.

85. Installers for Windows and macOS
------------------------------------

Until now, on Windows and macOS py-pdftools was installed from its source,
by `install.bat` or `install.sh`, which need a Python 3.14 and the
internet. py-slowdown already had installers that need nothing, and I
made the same here. `tools/bundle-installer.py` takes a Python 3.14 of
python-build-standalone, pinned with its SHA-256, installs py-pdftools
into it with its libraries and pyHanko, trims Qt as the AppImage does,
and runs `packaging/installer/check.py` with it: an annotation and page
labels written and read, a PDF made with reportlab, a document opened in
the window. On Windows, Inno Setup makes of that folder an installer for
the user or for everyone, with a Start-menu entry and py-pdftools in
"Open with" of PDF documents (a type of its own, so that it takes no one's
default program); on macOS, an application in a disk image, which the
Finder offers for PDFs. GitHub makes both, each on its own system, with
every tag, installs each, runs the check again, uninstalls it and adds
them to the release; `tools/release.py --installers` then signs them
here and copies them to Codeberg.

The first try for macOS failed: no build of pikepdf for the Mac. Since
version 10.14 pikepdf publishes its Mac builds only for Apple Silicon and
macOS 15, and PyMuPDF only for Apple Silicon too. So there is one image,
for Apple Silicon, which asks for macOS 15, and none for Intel, where
py-slowdown has two. The packages are never compiled on the way
(`--only-binary`): without a build for the system, the installer is not
made.

86. Pages as pictures
--------------------

I wanted a tool that takes the text out of a document by making
its pages pictures, all of them or some. It is in File > Save a copy > With
pages as pictures, and on the command line as `py-pdftools rasterize`
(`pages/rasterize.py`). Like a smaller copy, it is made from the file as
saved, and never over the document open; once written, it opens in a
new tab beside the document.

Each page chosen is drawn by MuPDF, with its annotations and fields, at the
resolution asked (300 dpi by default). Then the page receives a new, empty
content stream and empty resources, and the picture is put on it as PNG or
JPEG. I did not empty the old streams: in a PDF two pages may share their
content or their resources, and emptying them would have blanked a page
that was not chosen. The objects nobody uses any longer, the fonts among
them, go when the copy is saved; a test looks in every object and stream
of the file to see that the words of those pages are not there. The
annotations and the fields of a page are deleted once they are in its
picture, or they would show twice, and a field would keep its value as
text.

Two cases needed care. A turned page is drawn unturned and turned again
afterwards, so that the picture fills the page as stored and `/Rotate`
still shows it as before; and a page with a crop box keeps its visible
size. A very large page (a map, a poster) would pass a thousand million
pixels at 600 dpi, so above 120 million it is drawn at the resolution that
fits. Bookmarks, page labels, links, the pages not chosen and the
protection of the file stay as they were.

87. A lower properties dialog
----------------------------

With a single annotation, the properties dialog had grown taller than a
laptop's screen, and most of its height went to the part Textual criticism,
which few annotations use. I made it collapsible. Its fields now fold under
one line that shows the entry as in an apparatus
(`Conjecture: lemma ] reading A`), cut at sixty characters with the whole of
it in the tooltip; an arrow unfolds them, and ticking the part unfolds them
as well, since then they have to be filled. The dialog is about 250 pixels
lower. Making it lower again on folding needed the layouts to be done anew
by hand, after Qt's own pass: before that, the minimum height still counted
the folded fields.

88. Resetting all settings
--------------------------

I wanted a way to reset all the settings from the Help menu,
with a confirmation and a backup. All of them are in one file,
`config.toml`, so the reset is to move that file aside, renamed with the
date and time (`config.reset` in `core/config.py`); a move is a copy and a
deletion at once, and the settings can never be lost without their copy.
The other files of the folder are the user's work, not settings (stamps,
signatures, digital IDs, recipes, profiles), and stay.

The order mattered. Each window writes what it keeps of itself (its size,
its toolbars) when it closes, so a file removed while windows were open
would come back, half written, at the end. Help > Reset all settings
therefore closes every window first, as Quit does, each asking about its
unsaved changes; if one stays open, nothing is reset. Only then is the
file moved, a message says where the copy is, and the program ends. It
does not start again by itself: that would need a different command for
the AppImage, the installers and the source, and starting it is one click.

89. A black box in a smaller copy
---------------------------------

A course programme of mine had, in its smaller copy, a black block
where the university's logo was, on every page. The logo was not a
picture at all but paths, drawn over a white box, and the white of the box
was lost: in the content of the page the box is filled after `1 sc`, a fill
colour given with no colour space before it, which is legal (the colour
space at the start is DeviceGray). I looked for the step that lost it,
taking away the parts of the page one at a time, and found it in MuPDF's
`rewrite_images`, which I used to draw the pictures again. To find them, it
passes the content of every page through its filter, and the filter drops
such an `sc`. The save with `clean=True` used the same filter.

So `pages/reduce.py` now draws the pictures again itself. For each picture
it takes the highest resolution at which it is shown (a picture shown on
two pages counts at the sharpest), makes it smaller with MuPDF's scaler,
and writes it, as JPEG, into the same object, its soft mask made as small
with it. Pictures in black and white, masks and pictures MuPDF cannot read
are left as they are. The content of the pages is never parsed again: it is
only compressed again, byte for byte, which gave back most of what
`clean=True` saved (the copy of my file is 588 KB, against 576 KB
with the fault). Pages as pictures lost `clean=True` too. A test draws the
same `1 sc` box and checks that it stays white and that the content of the
page is the same, byte for byte.

90. Closing a document, not the program
---------------------------------------

Ctrl+W had to close the current document (its tab) and leave the program
open, and Alt+F4 the program. Ctrl+W was Close window: with the last window
it ended the program. It is now File > Close document. With other documents
open it closes its tab, or its window if it has one of its own; with the
last one, an empty window (or tab) is opened first and then the document's
is closed, since with no window left Qt would end the program. The question
about unsaved changes comes before that, while the document is still in
front: at first it came after, when the empty tab had already taken its
place, and I saw the document closed before being asked about it. If the
user keeps the document, nothing else happens. Quit keeps Ctrl+Q and takes
Alt+F4 as well. On Linux desktops the window manager usually takes Alt+F4
before the program sees it, and closes the window in front: with one window,
which is the usual case, that ends the program as well.

91. A larger picture in a digital signature
-------------------------------------------

I found the picture of the handwritten signature too small in a
digital signature, next to the text under it. The text took a fixed
height under the picture, its lines and a margin, and pyHanko adds ten
points of its own around a text box, so in a box some 47 points high,
as I drew it, the picture had only 28. Those ten points are now
two, the text sits at the foot of the box, and the picture takes a share
of the height chosen in the dialog to sign (Size, 75 % at first, from 30
to 100): the rest goes to the text, and if the text needs more, it is
written over the foot of the picture, which pyHanko draws first. The
picture is also scaled up to that height when it is smaller, not only
down. The height of the box is known before signing: the area dragged,
or the empty field of the form that is signed. A test reads the
signature's look in the file and checks that the picture is drawn as
high as asked.

92. A frame while a box is dragged
----------------------------------

I could not see the box while dragging a text box. The tools that
drag a box showed, while the mouse moved, the annotation itself as it
would be: a text box with no border and no fill, or a typewriter text,
is nothing on the page until it has text, so nothing showed where it was
going. Such a box now has a frame of dashes around it while it is
dragged, the same as Select's, and the other tools that drag a box
(rectangle, ellipse, cloud, area, redaction) have it too. A test paints
the box being dragged and finds the frame along its edge.

When I tried it, the frame was still missing, and only Signature
showed one. The program running was the installed one: with the setting
to keep running in the background, the copy started from the source
gives its files to the one already running and ends, so the change was
never seen. I also wanted a frame with Note, which has none to
drag: a click puts its icon there. Note and Attach file now show, while
the button is held, a frame of dashes the size of the icon as it is seen,
where it will go; it does not follow a drag, since the icon goes where
the button was pressed. The frames of Select, Signature and Note are made
by one method now.

93. The line of a strikeout, lower
----------------------------------

I found the red line of a strikeout some points higher than the
text it crossed. The window drew it at the middle of the words' box, and
that box goes further down under the baseline (for g, p, q) than the
small letters go up above it, so its middle falls near the top of the x.
MuPDF, when it writes the annotation in the file, draws the line at 3/7
of the box's height from its foot; the window now draws it there too, so
what is seen while working is what is saved. At 24 points the two were
2.3 points apart. A test draws the same strikeout both ways and compares
the height of the red line.

94. The name of a tool in its tooltip
-------------------------------------

I wanted the name of each tool (Note, Text box...) in the
tooltip of its button, which showed only what the tool does. The
program already wrote, on every button of the toolbars, a tooltip with
the name in bold, the key and what it does, but Qt gives a button the
tooltip of its action again each time the action changes, and choosing
a tool changes it (it becomes checked): after the first click, every
tool button was back to the plain description. The tooltip is now made
when it is about to show, by a filter of events on each button, so it
also follows a key changed in Settings. A test chooses a tool and asks
its button for its tooltip.

95. The program's own icons on a dark background
------------------------------------------------

I found the Signature button unreadable on a dark background.
The icons come from the desktop's icon theme, and the program brings
its own SVGs for the names a theme has not: with Papirus, mine,
those of Signature, Typewriter, Area highlight, Check mark, Stamp and
all the modes. They were drawn for a light background: lines of a middle
grey, some strokes almost black, and Signature's a dark navy blue. Each
of them is now drawn from its SVG every time it shows, by an icon engine
of its own (QIconEngine with QSvgRenderer), and on a dark interface its
dark colours are replaced by light ones; the marks on a light fill of
the icon itself, such as the letters on Highlight's yellow, are kept. So
the same icon follows a change of theme while the program runs, which a
second set of files, loaded once, would not. A test draws the Signature
icon in the light and in the dark theme and measures its darkest pixel.

96. More themes, and a choice of icons
--------------------------------------

I wanted a way to choose among several themes and icon sets,
as Calibre has (I read its source for this: its palettes, its icon
themes and its viewer). Four colour themes joined the four there were:
Nord, a dark blue-grey; Solarized, light and dark; and Sepia, warm paper
with brown ink. Each is a whole palette, as the others, and a test
checks that the text on its fields and the text of what is selected
reach a contrast of 4.5 to 1. That test caught the old light theme, whose
selection gave 4.0; its blue is a little darker now, and so are those of
Nord and Solarized, which were near 3.5. Solarized's own grey text is
faint on its cream, so the light one has a darker grey.

The icons are a new setting: those of the desktop's icon theme, as
before (the program's own where the theme has none), the program's own
everywhere, or any icon theme installed, found by reading the
index.theme of each folder where Qt looks for themes (themes of cursors,
which have no icons, and hicolor, which every theme falls back to, are
left out). The icons the program has a file for are now chosen when they
are drawn, by the same engine as before: the theme's while the theme
has one, the program's own otherwise. When the theme was asked once,
at the start, an icon taken from one theme stayed empty after a change
to another theme without it. Both choices are in Settings > Appearance
and in View > Theme and View > Icons, which change them at once in every
window and keep them. Tooltips get the palette too: Calibre notes that
they keep the old colours otherwise.

97. A note dragged: its pop-up window
-------------------------------------

I wanted the Note tool to take the size of a box dragged, as the
Text box does. It cannot: a note is an icon, and readers draw it at a
size of their own. MuPDF keeps it at 16 points; a larger rectangle,
asked of PyMuPDF or written in the file, came back as 16 by 16. (In an
earlier stage I had written that changing it made MuPDF crash: with
this version it does not, it only ignores it.) What a note has of a size
is its pop-up window, an annotation of its own, linked to the note, where
readers show its text. So dragging with Note now draws a frame of dashes
that follows the mouse, and the note made, its icon where the drag
began, has its pop-up where the box was. The annotation keeps the
pop-up's place, read and written with the file, and moving the note
moves it too. PyMuPDF's own popup_rect and set_popup ignore the turning
of the page, and on a page turned 90 degrees they put it elsewhere: the
pop-up's /Rect is read and written directly, as the other rectangles. A
note without a box keeps the pop-up MuPDF gives it, and two notes are
the same whatever pop-up one of them lacks. Tests drag with Note, and
write, move and read again a note with its pop-up on a page turned and
not.

98. Attached programs are not opened
------------------------------------

Reading Calibre's source, I found that it refuses to open a local file
whose extension makes it a program. Here a double click on an attached
file wrote it to a temporary folder and gave it to the desktop: on
Windows, a PDF carrying invoice.exe, or a script in .js or .vbs, would
have run it. Such files are no longer opened. A list of extensions
(core/runnable.py: Calibre's, made longer with installers, shortcuts and
the files that run on macOS and Linux, such as .app, .desktop and
.AppImage) decides, whatever the case of the name and with the dots and
spaces at its end that Windows drops, so that "bill.exe." is caught. The
user is told why, and may save the file to open it themselves. A link
to a local file of that kind is refused too, without that offer, since
the file is already on the computer; links that start a program were
already not followed. Tests try names that run and names that do not,
the panel of attached files, an attachment's annotation and a link.

99. Errors that nothing caught, shown
-------------------------------------

An error inside the window that no part of the program caught went only
to the terminal, which nobody sees who starts the program from the menu:
the user saw, at most, that something had not happened. Calibre shows a
dialog instead, and so does py-pdftools now: what failed, in one line,
and the details (the versions of the program, Python, Qt, PySide6 and
PyMuPDF, and the traceback), with a button that copies them for a
report. The error is still written to the terminal. An error in another
thread reaches the window by a queued signal, since a dialog can only be
shown from the main thread; Ctrl+C in the terminal shows nothing; and
while one dialog is open, other errors go only to the terminal, so that
a fault repeated on every movement of the mouse does not bury the window
under dialogs. A test raises errors in the main thread and in another.

100. Fusion where the native look ignores the colours
------------------------------------------------------

The themes of the program are palettes, and a palette is only a request:
the style that draws the widgets decides whether to follow it. Breeze,
on Linux, does; the styles of Windows 11 and of macOS draw with the
system's colours, so that Nord or Sepia would have come out half done
in the installers for those systems. Calibre, for this reason, uses
Qt's Fusion style whenever it applies colours of its own. py-pdftools
now does the same, only where it is needed: when a theme of the program
is chosen and the style Qt started with is one of those, Fusion takes
its place, before the palette (setting a style may set its own palette),
and "As the system" gives the native style back. On Linux nothing
changes. A test pretends to start on Windows 11's style and on Breeze.

101. The theme kept, and followed
---------------------------------

Two more things from Calibre. When KDE's colour scheme is changed while
a program runs, KDE's own layer in Qt gives the program the new palette,
over the one the program had set: a theme of the program, Nord say,
would have been lost until the next start. An event filter on the
application now notices the change of palette and, if the colour of the
windows is no longer the theme's, sets the theme again, once, a moment
later. It compares with the theme applied last, not with the one in the
settings: the first version did the latter, and a test caught it
undoing a theme just applied but not yet saved. And with the system's
colours, a switch of the system between light and dark now draws the
program's icons again and takes the matching variant of the icon theme
(styleHints().colorSchemeChanged). A test sets a palette from outside,
with a theme of the program and with the system's.

102. The window back on a screen
--------------------------------

The window opens where it was left, by Qt's saveGeometry and
restoreGeometry. Calibre keeps, besides, which monitor it was on, because
Qt brings back a window from a screen that is gone but not always from
one whose size or arrangement changed: a window left on a large monitor,
opened on a laptop, may come out larger than the screen, or with its
title bar out of reach. After restoring, the window is now made no larger
than its screen, and if no screen shows the top of it, where it is
grabbed to be moved, it is centred on the nearest one. A window that
fits is left exactly where it was. A test puts one on a monitor that
is not there, one larger than the screen, and one that fits.

103. Quotes as typed
--------------------

A keyboard has straight quotes; books have curly ones, or guillemets.
Calibre's viewer finds either for either, and now so does every search
here: Find and highlight, Find all and the search to redact, which build
a regular expression, put a class with every kind of quote where the
query has one; Find as you type, which goes through an index with
str.find for speed, has the quotes of the index's text, and of the
query, made straight, one character for one, so that the places found
stay where they were. "don't" finds "don’t", and a phrase is still found
across a line break. The test needed a font of its own: Helvetica, the
PDF's, has no curly quotes, and the first page I wrote for it had none.

104. The screen kept on in a presentation
-----------------------------------------

During a talk nobody touches the keyboard, and after some minutes the
system dimmed the screen. Calibre's viewer keeps it on, on Windows and
macOS; here a presentation now does it on the three: on Linux by the
freedesktop service org.freedesktop.ScreenSaver, over D-Bus (its Inhibit
gives a number that UnInhibit takes back at the end), which KDE, GNOME
and the others offer; on Windows by SetThreadExecutionState; on macOS by
caffeinate, a program of the system, bound to the program's process so
that it ends with it. Where none of them answers, the presentation goes
on as before. The tests replace the functions of the system, so that
running them does not hold the screen of whoever runs them; one checks
that a presentation asks at the start and gives back at the end.

105. The copies of opened attachments, deleted
----------------------------------------------

To open an attached file, the program writes a copy of it in a temporary
folder and gives it to the desktop; those folders were never deleted
(a TODO in the code said so). Deleting them when the window closes, as
the TODO proposed, could lose work: the program that opened the copy
may still have it open, and its user may have changed it and saved it
there. So the copies now go into one folder of the program's own, a
folder for each, and at each start the program deletes those untouched
for two days, counting from the newest file in them, so that a copy
changed yesterday stays. On Linux /tmp is emptied at each start of the
system anyway; on Windows the temporary folder is not. A test makes an
old copy, a new one and an old one changed today.

106. Reading aloud
------------------

Calibre's viewer reads books aloud, with the word being said marked on
the page; View > Read aloud (F12) now does it here, with Qt's
QtTextToSpeech, which speaks with the system's voices: speech-dispatcher
on Linux, those of Windows and of macOS. It reads from the page in view
on, page after page, leaving out the pages without text, and the view
follows; Shift+F12 pauses it, and the speed, faster or slower, is kept.

The plan was to mark the word, by the signal sayingWord. Tried with a
real voice, speech-dispatcher's said everything and sent no word at all,
so on Linux nothing would have been marked. So each page is now said one
sentence at a time (cut after . ! ? ; or :, and at a space if a sentence
runs past 400 characters, as a list without full stops does), and the
sentence being said is marked, lightly; where the voice tells the word,
it is marked too, inside it. A first trial with the real voice seemed to
stop after the first page: my script, without a guard for __main__, was
being run again by the program's processes that draw the pages. With the
guard, the voice went through the three sentences of two pages and
ended by itself.

QtTextToSpeech comes with the PySide6 of Fedora and of the other
distributions, but on PyPI it is part of PySide6-Addons, a large package
apart; the program depends only on PySide6-Essentials, so the module is
an extra (py-pdftools[speech]), and where it is missing the command says
so instead of reading. The tests use a voice of their own, which says
nothing and sends the signals a real one would.

107. Pages as pictures, a step
------------------------------

Pages as pictures (stage of version 1.17.0) was a command of the window
and of the command line; Run steps on several files did not have it. It
is now a step there, the first of the list: which pages, the resolution,
PNG or JPEG, grey or not, as the dialog of the window has them. First,
because a step of OCR after it gives the pictures a text that can be
found again, which is how a scanned look with searchable text is made of
a whole folder. The step is the command py-pdftools rasterize, as the
other steps are commands, already tested by themselves; a test runs it
on a file of two pages, the first made a picture.

108. The redacted copy: only the redacted pages rewritten
---------------------------------------------------------

The redacted copy was saved with clean=True, which passes the content of
every page through MuPDF's filter, the pages with nothing redacted too.
That filter once turned a white fill black (a letterhead's logo, in a
reduced copy, at the stage of version 1.18.0), and since then reduce.py
and rasterize save without it; redaction still did. I tried to make the
fault happen again with this MuPDF (1.28.6), with colours given by sc and
scn with no colour space before them, as PDF allows: it did not, and only
an invalid file came out changed. But the filter still rewrites every
page, which a redaction has no need of: the pages redacted are rewritten
by apply_redactions itself, and garbage=4 still drops the fonts and
pictures that only the redacted parts used. So the copy is now saved
without it, and every page without a redaction keeps its content exactly
as it was. A test redacts one page of two and compares the other's
content, byte for byte, and checks that the redacted text is gone.

109. A save lost to the automatic preview
-----------------------------------------

The release of 1.19.0 stopped twice at its tests. The first time the
RPM's check failed two new tests of Note, whose half a point of
tolerance was less than a pixel in its smaller window: a click falls on a
whole pixel, so the tolerance is now a pixel at the zoom of the view. The
second time a test of Impose failed that had failed once before under
load, and that I had taken for slowness: Save, with no result yet, runs
the command and writes the file when the run ends. Waiting longer did not
help, and the log of the workspace showed why: two runs, the second
started before the first ended. It was the automatic preview, which
starts 0.7 seconds after an option changes; it did not look whether it
had been turned off since, nor whether a run had a save or an apply
waiting for it, and its own run took that one's place, so the save was
never made. On a busy machine the first run outlasted those 0.7 seconds.
A user could lose a save the same way, by pressing Save just after
changing an option. Save, Apply and Preview now stop the preview due,
and the automatic preview does nothing when it is off or when a run is
awaited. A test fires the preview in the middle of a save's run, and
four runs of every test at once, with 28 processes, passed.

110. Sharp pages with the graphics card
---------------------------------------

I found the text blurred at every zoom, even at 180 %. The pictures of the
pages are rendered at the zoom of the view, a pixel of the picture for a
pixel of the screen, so nothing should have been scaled; and offscreen,
where the tests draw, a capture of the view was identical, pixel by pixel,
to MuPDF's own rendering. But I draw the pages with the graphics card (stage
35), which the offscreen display does not have. In Xvfb, whose OpenGL is
done in software, I captured the screen with ImageMagick's `import` (a
capture of the OpenGL surface itself comes out white), and the text had
twice as many grey pixels between black and white as MuPDF's. The cause was
where the page falls: centred in a window, it began at 63.5 pixels, and its
top at 21.6. Qt's painter for the processor moves a picture that is only
moved, not scaled, to a whole pixel; OpenGL samples it where it falls,
between two pixels, and smooths every letter. The pictures of the pages, and
the tiles of a deep zoom, now draw themselves: when one is shown at its own
size (within a pixel over its width, as the zoom and the scale of the
rendering are rounded to three decimals) it is put on whole pixels and
copied as it is, without smoothing. Both edges of the picture are rounded,
not only its corner: the tiles of a deep zoom, each rounded alone, could
otherwise leave a column of white between them. A stand-in, a thumbnail or a
rendering of another zoom shown until the right one comes, is still scaled
smoothly by Qt. With the graphics card the captures are now identical to
MuPDF's at 73, 100, 180 and 237 %. A test paints a page's picture at 63.5
and 21.6 pixels and checks that it is drawn at 64 and 22, without smoothing;
another lays three tiles side by side, a little stretched, and finds no
seam.

111. What Calibre and PDFCraft had left for speed
--------------------------------------------------

I read both again, PDFCraft updated, for anything that
would make py-pdftools faster. Two readers went through them, each told what
py-pdftools did already, and I checked their claims against the code and
measured what I could. Neither has a trick that would make it several times
faster; they had seven smaller things, and I did them one by one.

One idea I measured and dropped. PDFCraft plans, and its reader suggested,
recording each page once as a display list and replaying it for every zoom
and every tile of a deep zoom. On six documents of mine (scans, two
dictionaries, a brochure, the manual) it saved almost nothing, and was
sometimes slower: what costs is decoding the pictures, and MuPDF keeps them
decoded between renderings in each process already.

The processes that draw the pages started when the first page was asked
for, and starting one, a Python that imports PyMuPDF, takes 0.3 to 0.4
seconds here. Calibre's viewer keeps a worker started in advance. Those of
the pages in view now start with the program, before its window is built;
the window takes long enough that they are nearly ready when the first
page is asked for, which came after 310 ms instead of 410 in a test that
opens a scanned dictionary. A process that dies with a page is replaced at
once, not when the next page is asked for.

Calibre starts its background workers, those that index the text of the
books, at a lower priority. The processes of the thumbnails now do the
same: a nice value ten higher on Linux and macOS, and "below normal" on
Windows (not "idle", which a busy computer might never give the time to
finish them). On an idle computer nothing changes; on a busy one, the pages
in view and the window come first.

The window kept the last sixteen pages it drew, whatever their size. A
page at a usual zoom takes some 4 MB, but on a dense screen at a high zoom
one can take 60, and sixteen of them a gigabyte. PDFCraft limits its
finished pictures by their bytes, letting one larger than the limit stay
alone. The window now does the same: 64, 256 or 768 MB by the memory
setting (Low, Normal, High), or half of the free memory with All, and the
last page drawn always stays. At a low zoom it keeps more pages than before.

PDFCraft's tests of speed time nothing: they run the same steps on a
document of 50 pages and on one of 500, and require that the long one ask
for no more work. A test of that kind now opens both, goes to the middle,
scrolls two screens and zooms in, counting the pages drawn and the
thumbnails made; it asks for the same, ten pages and 27 thumbnails, and
fails if the window ever draws in proportion to the document (with the
pages drawn ahead made a thousand screens long, it counted 100 against
1,000). Being counts, not times, a busy computer cannot make it fail. My
first version did, on its own: its second run wrapped the counter of the
first, which then counted both.

Measuring the next item, I found an old fault. After any change of the
document itself, made in a long document at page 40, the window came back
at page 19. It opens the changed file and shows it at the page it was at,
and then fills the list of thumbnails again; while the list empties and
fills, its current row changes, and the window took that for a click on a
thumbnail and went there. The list is now filled with its signals held,
and its current row set to the page shown, as the box of the page number
already did. A test makes a change at page 40 and finds the window still
there.

The main thing PDFCraft had was this: after an edit it draws again only
the pages the edit changed. In py-pdftools every change of the document
itself (labels, bookmarks, links, pages turned or moved, OCR) opens the
changed file anew, and the window threw away every page it had drawn and
every thumbnail, so after relabelling one page the whole screen was drawn
again, with a moment of white pages. PDFCraft keeps a revision number for
each page, and each edit says which pages it touched. Doing that here
would have meant teaching eighteen kinds of change to say so, and undo and
redo as well.

I gave each page a fingerprint instead (core/pageprint.py): a digest of
everything its drawing depends on, its content, its fonts, pictures and
forms, its annotations, its size and its turn, and the layers of the
document. Each reference to another object is replaced by that object's
own digest, so the fingerprint does not depend on how the file numbers its
objects, which pikepdf numbers anew at every save; what is not drawn (the
destination of a link, the parent in the tree of pages) is left out,
which also keeps a page's fingerprint from changing when another page
changes. Before the document is closed for its next state, the pictures
are kept by fingerprint, and the new document shows a page's old picture
when its fingerprint is the same. Pages moved, undone or saved need no
more: they are found wherever they are. The rule is that a doubt means
drawing again: two pages that draw differently cannot share a fingerprint,
which matters after a redaction.

The first tries showed what a fingerprint must not see. pikepdf writes
the keys of a dictionary in another order, so values written inline are
read and their keys sorted. It compresses the streams that were not, and
qpdf turns hexadecimal and ASCII85 streams into Flate, so a stream of a
megabyte or less with only such filters is fingerprinted decompressed;
larger ones, and pictures (JPEG, JPEG 2000, JBIG2), as they are, with
their filter. Decoding JPEGs to compare them made it thirty times slower.
On six documents of mine the fingerprints now survive a save by pikepdf
and a reversal of the pages, and change for the page given a word more,
a turn, a smaller crop box or an annotation. A page takes one to four
milliseconds, nearly all of it reading and hashing its pictures, which
cannot be shortened without the risk of an old picture after a redaction;
so the fingerprints of the pages drawn and the thumbnails made are worked
out in the idle moments of the window, a few milliseconds at a time, and
a change finds them done.

On the scanned dictionary, at page 40, a change of the labels then showed
the pages in view after about 90 ms instead of 480 to 810 (the machine was
busy at the time, so the times swing; the change itself cost the same).
The tests count what is drawn: nothing for labels, a move of pages, two
undos and a save; one page and its thumbnail for a page turned. Settings
that change how pages are drawn (reading colours, sharpness, the
antialiasing) forget the pictures kept. Two of the new tests failed once
when all ran at once under that load: my helper that waits for the
window gave up while the first pictures were still coming. It now waits
until the pages in view and the thumbnails near them are there.

The test of saving still failed now and then when all the files ran at
once, never alone, not even twelve copies of it at the same time. What
it logged showed nothing wrong at the moment of saving: the same
fingerprints, all found among the pictures kept, the same zoom. Yet four
pages were drawn a moment later, by a timer, with nothing cleared and
nothing opened again. They were not this window's pages. The counter of
the test replaces the function that draws a page for the whole module,
and the window of the test before, closed but not yet destroyed, still
had timers that fired on a busy computer and drew its own pages into the
count. The tests now count only the pages of their own window, and so
does the test that counts the work of long documents.

PDFCraft reads the text of the pages in its workers, the visible ones
first. In py-pdftools the window read the words of a page itself, the
first time something wanted them: selecting text, the cursor over text,
the links found in the text. On dense pages that takes 5 to 15 ms (1,600
words on a page of a dictionary), and once 90; and the links read the
page twice, since the boxes of the words and their texts were kept apart,
each with its own reading. Now one reading gives both. And the first time
a page in view is drawn in the other processes, the same process reads
its words and sends them with the picture, so the window has them when
the page appears: on the scanned dictionary, the links of a page in view
took 0.1 ms, those of a page not drawn 51. A page drawn again at another
zoom does not read them again.

The last thing came from Calibre, which keeps the covers of its books on
disk, in a folder with a limit of size, the least used removed first.
py-pdftools now can keep its thumbnails so (Settings > Performance, off at
first). Each one is named by the fingerprint of its page, the size of the
thumbnails and the antialiasing, not by the file: a page changed has
another fingerprint, so an old thumbnail is never shown, and the same page
in another file is found too. They are stored as their bare pixels, the
quickest to read, at most 200 MB. Looking them up means working out the
fingerprints of the pages, a few milliseconds each on a scan, so it is
done a few at a time between the window's other work. On the scanned
dictionary, opened again at page 300, the thumbnails in view came after
about 100 ms instead of 410.

Pictures of pages on disk have one risk in a program that redacts: those
of a document redacted later would still show what the redaction covers.
So it is off at first, and every thumbnail kept is removed when a
redacted copy is written (in the function that writes it, before anything
else) and whenever the setting is off, also at the start. The manuals say
so, with a new picture of the page of settings.

112. Plain text, a question before closing, recent documents, a hidden panel
----------------------------------------------------------------------------

The text of a document could already be saved as plain text, but only by
choosing "Plain text (*.txt)" in the list of types of the dialog, which
always started with a name ending in .md. Nobody finds that. So File >
Export now has two items, Text (Markdown) and Text (plain, UTF-8), and each
dialog starts with its own type; HTML is still in both. The report of the
annotations had only Markdown. It now has a plain version too, made by the
same function with one more argument: the headings underlined with = and
-, as in old text files, the bullets as hyphens, the marked text between
quotation marks and indented, and no bold or italics, also in the entries
of textual criticism.

The second request was a question before quitting with several documents
open, since one Ctrl+Q closed ten tabs at once. It is asked in two places:
by Quit, for all the windows, and when a window of tabs is closed with its
own button, for the documents in it. Empty tabs are not counted, and Quit
does not ask a second time when it closes the windows of tabs. The
question has a box "Warn me again next time"; unticked, it turns off the
setting, which is also in Settings > General. In the tests the question is
answered by a fixture for all of them, since many tests close windows with
two tabs, and a file of its own replaces that answer to check what is
asked, and when.

Trying these, I found an older fault: File > Open recent opened the
document in the same window, so the one being read went away. A recent
document now opens in a new tab beside it, as Open in a new tab does; in
a window without a document it opens there, and a document already open
somewhere is only brought to the front. A file that can no longer be
opened leaves no empty tab behind.

Then I kept the Annotations panel from opening by itself with the
mode Annotate. It took half the window on a small screen, and was not
needed to draw or comment. The panel was part of each mode's kept
arrangement, so hiding it once was not enough: the arrangement brought it
back. Now, after the arrangement is restored, the panel is shown or hidden
by a setting of its own (Settings > Appearance, off at first), as was
already done for the bookmarks; F4 still shows it at any time.

I also saw the view jump at every save, to the top of the page in
view. Saving reads the document again from the file just written, and the
window then went to the page it was on, which means its top. Now the
position of both scroll bars is kept before saving and given back after,
when the zoom is the same; a test scrolls into a page, saves, and checks
that nothing moved (it fails without the fix).

I still saw it, in other ways of saving: a change of page labels in
Foliate, or undoing one, also reads the document again (from a working
copy) and went to the top of the page. So the view is now kept in the one
place all of them go through: when the window closes a state of the
document to show the next, it notes both scroll bars, the zoom and the
extent of the pages; when the next state is shown with the same pages, the
view goes back there, and the show_page that follows, to the same page,
leaves it. A change that moves or turns pages lays them out differently,
and still goes to the top of the page.

Before the release, the tests run without a desktop theme (as in the
forges' machines and in the RPM's check) found that hiding the panel had
broken the test of the eraser. Nothing in the panel erases: with it gone,
the page was wider, the zoom larger, and the eraser's radius, seven pixels,
fewer points of the page. The eraser erased only around each position the
mouse reported, and the test's one move, 20 points across a stroke, now
fell on both sides of it. A real hand moving fast does the same. So the
eraser now also passes through the points between two positions, at most
a radius apart, for drawings and for the other annotations; a new test
makes one move of 40 points at 200 %.


113. The release of 1.20.0, and what it taught
-----------------------------------------------

The release of 1.20.0 took longer than any before it, and showed why. The
%check of the RPM ran the 872 tests one after the other, with Fedora's
Python: eleven minutes, where tools/test.py takes under one. Then pytest
took minutes more to quit. The debugger showed it inside the destructor of
the application, deleting what the desktop's style, Breeze, keeps of every
window it ever drew; after hundreds of tests in one process that was five
gigabytes. Copr then runs the same %check again. So the %check now runs
tools/test.py, with the system's Python and the package installed in the
build root, as Fedora's own macro does: the whole RPM is built in about a
minute, and each short process has little to delete when it ends.

The tag's tests on GitHub's Mac, which run only for tags, also failed once:
a signature's frame, dragged 150 points wide, was 151.1 there. The mouse
moves in whole pixels, and at that Mac's zoom a pixel is more than a point;
the test now allows half a pixel at each end.

114. Annotations in a separate file
---------------------------------

Skim, the PDF reader for the Mac, keeps its notes outside the PDF: in the
file's extended attributes, or in a `.skim` file beside it. I read its
source to see how, and wanted the same here, as a choice: some documents
are not mine to change, some are under version control, some are signed,
and an annotated PDF that differs byte for byte from the original is a
nuisance in all three cases.

Skim's way did not fit as it was. Extended attributes are lost by many
copies, by mail and by Git, so I chose a visible file beside the PDF:
`book.pdf.pdfnotes`, or, if the folder cannot be written, one in the
configuration's folder. The name keeps the whole name of the PDF, so the two
sort together and cannot be mixed up, and ends in an extension of its own
rather than `.xml`, so that the desktop can tell these files apart. I also
wanted them out of sight in the file manager. By default the name begins
with a dot (`.book.pdf.pdfnotes`), which Linux and macOS hide, and on
Windows, where a dot hides nothing, the file is given the attribute of
hidden after each save (and has it taken away just before, since Windows may
refuse to put a file in the place of a hidden one). A setting turns this
off; both names are looked for when opening, and the next save moves the
file to the name the setting asks for. It is XML of the program's own, not
XFDF, because XFDF has no place for the tags, categories, groups, layers,
attached files and textual criticism, and nothing may be lost when going
from one way to the other. Skim also leaves the PDF's own annotations where
they are, and lets you edit them only after converting them. Here the
separate file holds the whole state of the annotations, and those of the PDF
are edited too: each one that came from the PDF keeps its object number and
a fingerprint of how it was. On opening, the PDF's annotations that are
still as they were give way to those of the file, changed or deleted; those
that another program added or changed are shown as well. The fingerprint,
not the number, recognises them, since a program that saves the PDF whole
renumbers its objects. Going back to the PDF is then an ordinary save: the
annotations that came from it are changed where they are, as py-pdftools
always does, and the deleted ones are taken out.

File > Annotations in a separate file switches a document from one way to
the other and saves at once. When the PDF has annotations of its own, it
asks whether to leave them in it or take them out, so that other programs
show it clean. Taking them out first lost whatever py-pdftools does not
model: another program's keys, its drawing of the annotation, its
identifiers. So the separate file now also keeps an exact copy of the
objects of each annotation taken out: its dictionary and streams as they
were stored, with its pop-up and its replies, while references to the
page, to layers and to other annotations are only noted. Going back, those
objects are put into the PDF again with new numbers, and only then does
the ordinary save change them in place, as you changed them. A copy is
found by an identifier the annotation carries, not by its fingerprint, so
that an annotation that was edited still gets its own objects back. One
trap was PyMuPDF's way of writing a stream: given the stored bytes, it
drops the /Filter of the dictionary, so the stream is written first and
the dictionary after it.

A change of the document itself (pages turned or moved,
labels) still has to write the PDF, and then the program asks whether the
annotations go into it as well. The file also keeps the rotation of each
page, because the coordinates of an annotation are those of the page as
shown: a page turned later by another program would otherwise carry its
annotations to the wrong place. The window watches the separate file too,
so that a save from my other computer, through Dropbox, opens it again.

Skim's own `.skim` files can be imported as well (File > Import
annotations > From Skim's notes). Skim writes them in two forms: a property
list, with colours as lists of numbers and the text of a note in RTF, or
an archive of NSKeyedArchiver, with Cocoa's colours, fonts and dates
archived as objects. Python's plistlib reads both, and the archived objects
are rebuilt by a small unarchiver. The points of a line, of a highlight and
of an ink stroke are counted from the corner of the note's rectangle, in
the PDF's space; once placed on the page as shown, they are ordinary
annotations.

115. Escape, and flattening only some annotations
-----------------------------------------------

After 1.21.0 I wanted Escape, while writing a note or a text box, to keep
what was written and go back to the document; it threw the text away. My
first change did nothing in the real window, although its test passed: the
test called the editor directly, while in the window Escape is also the
shortcut of Edit > Deselect all, which takes the key before the editor
sees it. The editor now claims Escape for itself, and the test presses the
real key. I looked at how PDFCraft handles it: there Escape goes one step
back each time (a shape being drawn, then the selection, then the tool),
and a finished annotation returns to the tool Select. Here Escape while
writing keeps the text and returns to Select at once; with nothing being
written, it clears the selection first, and then leaves the tool.

Flattening existed only as a copy, of all the annotations, and the text of
a note or the comment of a highlight was lost in it: only the icon or the
colour is drawn. Now a dialog asks which annotations (all, those selected,
or those of some kinds), whether their comments are written on the page,
and whether in the document itself, as a change that Undo takes back, or
in a copy. The comments go in small boxes level with their annotation, in
the margin beside the text of the page, so as not to cover it, stacked
when several fall at the same height, or under the annotation when the
margins are narrow. Two things had to be learned on the way: the replies of
an annotation are notes themselves, and flattened they became stray icons,
so they are left out (their text is in the box); and the annotations not
flattened must survive the flattening exactly, which the copies of their
objects made for the separate files already did.

116. Notes for Skim, the settings of a separate file, and Pandoc
---------------------------------------------------------------

The settings of the separate file of annotations were in three places: a
check box in the menu File for the document open, and two settings on the
page Documents of the Settings dialog. I put them first in a submenu of
the menu Settings, and then, when that was not yet right, on a page of
their own, Annotations, in the Settings dialog. The box of the document
open is a strange thing for a dialog of settings, since it acts on a
document and not on the program: it is applied with OK or Apply, and if
the question that follows (whether the PDF keeps its own annotations) is
cancelled, the box shows again how the document is saved. A line of
introduction on that page made the whole dialog wider, and I took it out.

Skim's notes could be imported since 1.21.0; now they are exported too.
Skim's source says how it keeps them: in extended attributes of the PDF
file (compressed and split into pieces of 2 KB when long), and, on
request, in a `book.skim` beside it, which Skim offers to read when it
opens `book.pdf`. The export writes that file, as the binary property list
Skim writes today. One detail of Skim's reader decided the colours: it
takes always four components of a colour, so a list of three would make it
fail; every colour is written with four. Skim has fewer kinds than
py-pdftools: a squiggly underline goes as an underline, an area highlight
as a filled rectangle, polygons and freehand highlights as drawings, a
callout as a text box; insert-text marks, stamps and attached files are
left out and counted. The test takes every kind there and back, also on a
turned page.

The last part was Pandoc, to bring documents that are not PDF in and out.
The annotations report and the critical apparatus were already Markdown,
and so was the text of the pages; Pandoc makes of them Word, ODT, EPUB,
HTML or LaTeX documents. For the text I made the Markdown carry the
pictures of the pages as well, written in a temporary folder and named
where they are; Word, ODT, EPUB and HTML keep them inside, and LaTeX cites
them from a folder beside the file. In the other direction, a document in
Markdown, Word, ODT, HTML, EPUB, LaTeX and other formats becomes a PDF,
which opens in a tab. Pandoc does not write PDF itself; it uses LuaLaTeX,
XeLaTeX or Typst, the first that is installed. The first PDF lost all the
Greek of a test, because the font of LaTeX has none, and the program now
asks fontconfig for a serif font that has it (Libertinus Serif here).
Pandoc is optional, as tesseract is: without it the entries are turned off,
and the system check says what to install.

117. A faster start, and other engines to draw the pages
-------------------------------------------------------

I measured the start once more, from the program launched to the first page
of the user manual drawn: about 510 milliseconds. The measuring itself had
its traps. The processes that draw the pages start Python again and run the
main script, so a timing script without the usual guard opened three
windows at each start; and ending it at once, without letting the program
stop those processes, left them alive, holding the script's output, so that
each measurement waited for its time limit. Old and new code were compared
from a second copy of the repository, alternating starts, because the
computer was busy with other programs.

The largest wait was not where I expected it. The processes that draw were
ready before the window asked them for anything; the first page waited 90
milliseconds for a pause meant to gather several scrolls or zooms into one
drawing. The first drawing of a document just opened now goes at once.
Three smaller things followed: the panel of the mode OCR, which asked
tesseract for its languages, is made the first time the mode is entered;
the toolbars looked for their actions once for each toolbar, and now once;
and the filter that hides the tooltips, which sees every event of the
application, was costing 14 milliseconds while the window was built, so it
is installed half a second later, when no tooltip could have shown yet. The
first page now comes at about 405 milliseconds. Two other ideas did not pay:
drawing the first page in the window's own process (it would also lose the
protection of the separate processes against a page that crashes MuPDF), and
loading the code of the other modes only when first used, which saved three
milliseconds, because most of it is needed before the first page anyway.

Then I added a choice of engine for drawing the pages, as Okular has: it
ranks the engines that can open a kind of document and can ask which one to
use. I read its source for this (KDE, GPL-2.0-or-later). Here the engines
are MuPDF, as always, PDFium, the engine of Chrome, and Poppler, the engine
of Okular itself. Only the drawing changes. MuPDF still does everything
else, and it prepares each page for the other engine: it takes out the
annotations that the window draws by itself, and hands over a PDF of that
one page, in memory, which the other engine draws with whatever is left on
it, form fields included. PDFium comes in two ways, because the PySide6 of
pip has no Qt PDF and only Fedora's has: the Fedora package uses Qt PDF,
and the AppImage and the installers bring pypdfium2 (Apache-2.0 or
BSD-3-Clause; PDFium itself is BSD-3-Clause). Poppler is its program
pdftoppm (GPL-2.0-or-later), which reads the page from its input and writes
the picture to its output. The first comparison showed Qt PDF's pictures one
pixel narrower than MuPDF's: Python rounds 892.5 down, and MuPDF counts the
pixels of a page outwards, so every engine now takes its sizes from MuPDF.
Each engine draws a tile of a deep zoom by itself, and a turned page and a
page whose crop box is not its media box come out in the same place. If an
engine fails with a page, MuPDF draws it.

118. A list of ideas from other programs, and linearized copies
---------------------------------------------------------------

With the program doing most of what I needed, I wanted to know what other
free readers and editors of PDF do that it does not. I read the sources of
twelve of them: Calibre, Evince, MuPDF, Okular, PDF4QT, PDF Arranger,
PDFCraft, qpdf, Sioyek, Skim, Xournal++ and Zathura. From them came a list
of 88 ideas, each with where it is in the other program's source, why it
would help and what py-pdftools has today. I took out those I do not want
for now, joined those that are the same idea in several programs, and
ranked the rest by how hard each one is to build. They are being built in
that order, the easiest first, with a version after each level of
difficulty.

The easiest was a linearized copy ("fast web view"), from qpdf
(Apache-2.0). Such a file has the objects of its first page at its
beginning, with tables that tell a reader where the rest is, so a browser
can show the first page before the whole file has been downloaded.
Document properties already said whether a file was linearized, but
nothing made one. MuPDF stopped writing them in its version 1.26, so qpdf
makes the copy, through pikepdf; the copy keeps its version and its
protection. It is in File > Save a copy, and on the command line in
`py-pdftools pdf-version --linearize`, whose list of files now also says
which are linearized. Trying it, the command said of a file that was not
there that it "cannot be read as a PDF"; now it says that the file is not
found.

119. Moving, finding, and pictures of the pages
-----------------------------------------------

The next level of the list had fourteen small things, and I built them one
by one. Most were about moving through a long book. From Okular (KDE,
GPL-2.0-or-later) came a way to scroll a screen at a time keeping the last
lines in sight; Page Down already went to the next page, so it stayed so,
and the new commands went on Shift+Page Down and Shift+Page Up. From
Zathura (zlib) came the halfway jump, a search for a page by halving the
distance to the last place jumped from; from Skim (BSD) and Sioyek
(GPL-3.0) a place marked in each document, kept between sessions, to go
back and forth between a page and its notes; from Zathura and Sioyek the
labels of letters over the links in view, to follow one from the keyboard.
Writing the test of the mark showed an old fault: every Previous view
landed a gap between the pages higher than the place it came back to,
because the view keeps that gap above the height it is given. It now lands
where it was. From Evince (GPL-2.0-or-later) came the layout of the pages
kept for each document; this changed one thing that was otherwise: a
document opened again keeps its view turned, as it was left.

Finding got two choices: only the chapter shown, its bookmark of the first
level (Sioyek), and words near one another in any order, as calibre's
"near" (GPL-3.0). The menu of the text selected can look it up on the web,
with a list of sites that can be changed, which Okular, Sioyek and calibre
all have in some form; I put in the dictionaries I use, Logeion, Perseus
and the DLE. From Xournal++ (GPL-2.0) came a small toolbar beside the
selection, and from Okular, Skim, PDFCraft and Xournal++ a tool that copies
a framed area as a picture, drawn with the annotations as they are even
before they are saved, in a copy in memory. Evince copies the picture under
the pointer and the address of a link; so does this program now.

The rest worked on the file. PDF4QT (MIT) has a panel of the layers of the
pages; here it changes only the view, never the file, and the processes
that draw the pages had to be told which layers to hide. MuPDF (AGPL-3.0),
through PyMuPDF, makes the copies in grey or CMYK and the copies with text
as outlines; the first lost a white fill given without its colour space,
the same fault of MuPDF's content filter that had blackened a letterhead
before, so each page now names its colour space first. And MuPDF repairs a
damaged file without a word when it opens it, so the program now says so,
and qpdf checks the file and writes a repaired copy.

120. Pages over pages, crops, and a reading bar
----------------------------------------------

The third level of the list held eleven things of more weight. Some came
from qpdf (Apache-2.0) and MuPDF (AGPL-3.0, through PyMuPDF): another PDF
put over or under the pages, as `qpdf --overlay` does, for a letterhead
with a different first sheet; crops written into the file, each page to
its content or all to one box, as Skim (BSD) and PDF Arranger
(GPL-3.0-or-later) do; and, as `mutool trim`, what lies outside a crop
taken out of the file for good. PyMuPDF's matrix from the page to the PDF
loses the place of the crop box when the page is turned, so that
conversion is done by hand, and checked on pages turned all four ways.

Others were for reading. The picture of where a link goes, from Evince
(GPL-2.0-or-later) and Skim, shows a footnote or a reference without
leaving the page; the reading bar is Skim's; the frame over the thumbnails
is Okular's (GPL-2.0-or-later). The dark colours that keep their hues are
Okular's Invert lightness: each colour is inverted and its hue turned half
round, which keeps its lightness turned over and its hue as it was, so a
yellow highlight stays yellow; and the pictures can keep their colours, as
in Zathura (zlib) and Sioyek (GPL-3.0). The visual comparison now pairs the
pages by their words before comparing them, as PDF4QT (MIT) does, so that
one page added does not make all the later ones differ. E-books open, made a
PDF first, as MuPDF and calibre (GPL-3.0) read them. The text exported
takes the columns in order, with flags MuPDF added lately. And a stroke
drawn by hand can be steadied, as Xournal++ (GPL-2.0) does: the first way
I tried, a share of each step, could not be seen with a mouse, which sends
a hundred moves a second; the line now follows the pointer at a fixed
distance, as a string pulled along.

Trying it, I asked for some changes. A document that the program makes now
opens in a new tab, and the one open stays; the settings of the pen went to
the page Annotations of the Settings dialog; each page of the dialog can be
reset to its defaults, and Settings > Reset to defaults resets them all;
the options of OCR, which were half in General and half in the panel of
the mode, got a page of their own, with three more (the resolution, how
tesseract cuts the page, how many pages at once); System check went to the
menu Help; the properties of a document scroll; and the tool Link and the
searchable copy each stay in one menu only. Last, every page of the Settings
dialog got a Help button, which opens a page of the web browser, in English
or in Spanish, that explains each setting and says what it is at first; it
came out as 1.27.1.

121. Tables, more of OCR, and the tools of a reader
-------------------------------------------------

The fourth level of the list, of medium weight, began with tables: PyMuPDF
finds them, with or without rules, and they are exported as Markdown or CSV
or copied from a framed area, as PDF4QT (MIT) and Okular do. OCR got a list
of the user's own words, given to tesseract and never doubtful; blank pages
are skipped; a framed area can be read again in another language (a Greek
quotation on a Spanish page), its old invisible text taken out first; and a
page can be straightened, cleaned of specks and made black and white before
it is read, as PDFCraft (MIT OR Apache-2.0) and PDF4QT do. For the
straightening, the boxes of the words found on the turned picture are
turned back onto the page.

Then came things for reading and writing. Snapshots, from Skim (BSD), keep
an area in sight in a small window of its own; misspelt words are
underlined in notes and comments, with enchant, as in Evince
(GPL-2.0-or-later) and Okular; an empty window shows the recent documents
with their first pages, as Evince does; and SyncTeX goes both ways between
a PDF made by LaTeX and its source, as in Zathura (zlib), Sioyek (GPL-3.0)
and Skim, with the program synctex of TeX Live.

Some were for the file itself. Text scans can be made black and white and
stored with the compression of fax machines (CCITT group 4), often five or
ten times smaller, as PDF4QT does; my first test of what is a photograph
counted the grey paper of a page in uneven light as half tones, and so it
now judges each grey against the paper around it. The object inspector,
from PDF4QT, qpdf and `mutool audit`, shows the PDF as a tree, with the data
of its streams and its statistics. Photographs of pages are flattened to a
rectangle: MuPDF's own detector placed the corners badly on my test photo,
so the page is found as the large light region, its corners at the ends of
its diagonals; and PyMuPDF's `Pixmap.warp` fails with this MuPDF, so the
program calls MuPDF's `fz_warp_pixmap` itself. An accessibility check, as
PDFCraft's, goes through some twenty rules, with quick fixes for the
language, the title and the tab order. Last, the text selected can be given
to a language model to explain, translate or summarise it, as calibre
(GPL-3.0) does; it is off at first and meant for a model server on the same
computer (Ollama, LM Studio), so that the text does not leave it.

Running all the tests with Fedora's PyMuPDF, which is older than the one
of PyPI and is the one the RPM uses, showed that it does not find a table
without rules by its rules, and that reading a cell by its box took the
tail of a letter from the row above; a table is now looked for by its text
when the rules find nothing, and a cell takes the words whose middle is in
it. Three of my commits had put credits for PDF4QT in the row of PDFCraft
in the list of third-party software; they were moved where they belong.

122. The objects of the page, scans, and the keyboard
-----------------------------------------------------

Trying that level, I wanted a tool to select the objects of the
page itself: its blocks of text, its pictures and its drawings, to move,
resize, delete or recolour them, with a full menu. Annotations lie over the
page; these are in its content stream, so the tool rewrites only the
operators that draw each object, with pikepdf, and nothing else of the page
changes. A picture or a drawing is moved or resized inside `q … cm … Q`;
text cannot be wrapped so, because what it sets inside its block (the font,
the colour) must last for the text after it, so it is moved by changing its
own positions; and a deleted block of text keeps its state and loses only
what shows letters. The box of a picture comes from its matrix and that of
a drawing from its points, but the box of a block of text needs the widths
of its letters: MuPDF reads it on a copy of the page where a small mark is
put before each block and the other drawings taken out, and the pieces of
text it finds after each mark belong to that block. MuPDF itself writes the
colours of a drawing between the path and the operator that paints it, so
a new colour has to go just before that operator.

The last level of the list followed. Scanned pages can be cleaned, as
PDF4QT and PDFCraft do: straightened, cropped to their text, a spread split
at the gutter into two pages that share its content, all without writing a
picture again; the background can be made even, which does write the
pictures. The tilt search of OCR was fooled by the black borders of the
scanner and the shadow of the spine, so it is measured on the inside of
the page with its background made even, and the text and the gutter are
found by the edges of the picture, not by its darkness. Caret navigation,
as in Evince and the visual mode of Zathura, moves a caret through the
text with the keyboard, and selects; its keys come before the shortcuts of
the window while it shows. Last, pages can be scanned straight from a
scanner, with SANE's scanimage, as PDF4QT does; I have no scanner, so it
was tested with a scanimage made for the test, and it is an optional
feature. All this came out as 1.28.0.

The build of the RPM on Copr then failed: its tests crashed as Python
ended, after those of the tables, though not on my computer. In a container
of Fedora set up as Copr's, gdb showed why: the table copied to the
clipboard was a Qt object made in Python, which Qt deletes only when the
process ends, after Python is gone. Now Qt makes it, and the HTML is added
to it. The continuous integration found two more things, in the tests and
one in the program: on Windows the paths have the other slash, and its
splitting of a command keeps the quotes, which the editor of SyncTeX would
have received; on macOS a `#!` line cannot hold a path with a space. These
fixes came out as 1.28.1.

123. Ideas of other readers, and a program made faster
-----------------------------------------------------

The list of ideas had a few left without a level; I crossed out two
and took up the others. From Okular came three: three, four or six pages
side by side, an overview of the document (its ViewColumns); a dashed frame
around each link and each picture (HighlightLinks, HighlightImages); and
the order of the text by columns, by its XY cut. That cut divides the page
at its widest blank band, across or down, and goes on in each part, so a
title over two columns comes first and then each column whole. It failed
at first on lines that cross the gutter, since MuPDF may give them as one
line; so each line is first cut into runs where its words are far apart.
From Xournal++ came a formula written in LaTeX and set as a stamp: LuaLaTeX
(or pdflatex) makes it in the class standalone, in the colour of the tool,
and it is kept with its LaTeX as the text of the stamp. From Evince came
File > Open the folder it is in. The field of a note took the note's
colour, with its text black or white by WCAG's formula of contrast.

Then came some things of my own. Everything py-pdftools opens
and converts (e-books, Markdown, Word...) is now offered by the file
managers of the three systems; one module lists these formats, and a test
checks the desktop file, the Windows installer and the two lists of macOS
against it. File > Revert has F5; the Bookmarks panel went to F12. I first
offered F6 and then F12 as free, and both were taken (by the Form panel and
Read aloud), because I had looked for them in the source and not in the
running window; now I ask the window. I did not want Read aloud, and
it was removed, as was Help > Reset all settings. Full screen started at
the first page by an error (the action gave its "checked", False, which was
taken for page 0); now it starts at the page in view, and Shift+F11 starts
from the first.

Then came a refactoring aimed at performance. Everything was
measured before and after, the old and the new versions run by turns from
a second working tree, by their medians. The start went from about 530 to
510 ms: the spelling dictionary loads when there is text to check, and some
modules only when they are used. Opening 5,000 pages went from 218 to
179 ms: the size of each page is read once, pages without annotations are
not loaded to look for them, and the page labels are made once for each
state of the file, not five times. In scrolling, the window itself
computed the fingerprint of each page (by which a picture is kept across an
edit), up to 20 ms for a page with large pictures, and that showed as
stutters; now the process that draws the page computes it, as it already
read its words. A page change also updated all 126 actions of the window,
where only Previous and Next depend on the page: the window's work per step
went from 3.4 to 1.9 ms. The annotations are read asking only for the keys
each one has, which took 3,700 of them from about 560 to 480 ms; there an
emptied reply link, still among the keys, broke the groups at first, and
the tests found it. Last, a test on macOS had waited for ever: a process
stopped for taking too long never gave its page back, as the executor
did not notice. Now the window gives the page up itself after some seconds,
and the processes still drawing are killed when it closes. I tried
all this on a file made for it, of 300 pages with pictures, 5,000
annotations and a page of a million shapes. All this came out as 1.29.0.

The continuous integration of its tag then found two things. On macOS the
test that had waited for ever now ended, so the fix worked; but GitHub's
Mac took more than the test's 0.15 seconds to draw even the simple page,
and now only the slow page has that short limit. On Windows the install
failed: the installer took the newest Python on the machine, now 3.15,
for which lxml (that pikepdf needs) had no package yet, and pip could not
compile it. A user with 3.15 would have met the same, so the installers
now try 3.14 first. These came out as 1.29.1.

124. The rest of the speed, and a panel that comes back
-------------------------------------------------------

The tag of 1.29.1 failed again on Windows, now with Python 3.14, and so I
saw that my reason had been wrong: lxml 6.2.1 had come out that afternoon
without packages for Windows, and pip compiled it whatever the Python. The
installers now ask pip for packages first (`--prefer-binary`), which takes
the version before.

I asked myself whether some part would gain from being written in a
compiled language. I measured the candidates: the pages are drawn by
MuPDF, saved by qpdf and shown by Qt, all compiled already, and most of
the rest is the time of calling them. Rust would have meant a compiled
build for every system, for a gain that Pillow, already installed with
pikepdf, gives in C. Comparing two pages compared the rows of pixels and
grouped the changed cells in Python; Pillow now makes the difference and
the grid of cells, and the cells are joined by runs of each row: 15.6 to
5.7 ms a pair, drawing included. The ink of a page is found by Pillow's
`getbbox`. Reading the annotations was the larger part of opening a book
full of them, and PyMuPDF asked MuPDF for each number of each point; now
the array of points is read in one call and turned by the page's matrix,
kept while the page is read. A few points then fell a hundredth away:
MuPDF does its sums in single precision, so these do too, and the
annotations read are the same as before on pages turned every way. 5,158
of them took 640 ms instead of 1,070. Making the items of the annotations
only for the pages in view would have saved 80 ms of a second, and was
left.

Then I dragged the panel of the thumbnails to the edge of the
window and could not bring it back: Qt's border was a line one pixel wide
at the edge. I first kept the panel from closing, but I wanted to
close it and open it again. Now the border is wider and marked with dots,
and when the panel is closed it stays at the edge with an arrow; a double
click closes or opens it. That still failed on my desktop, since
at the very edge KWin takes the mouse to resize the window, so a click on
the arrow opens the panel, and the border is twice as wide while it is
closed.

A second survey followed, of eight other free programs (SumatraPDF,
KOReader, OCRmyPDF, Stirling-PDF, PDFsam, pdfcpu, cpdf and GNOME Papers),
and it found a fault of my own: the text of OCR was written with the PDF's
Helvetica, which has only the letters of Latin-1, so Greek, Cyrillic or
Hebrew that Tesseract had read well were saved as dots. MuPDF's fallback
fonts mended most scripts with PyMuPDF 2.1, but they turned Hebrew and
Arabic around, and Fedora's MuPDF has none. I took instead OCRmyPDF's
glyphless font, Occulta, by James R. Barlow, under the Apache licence, and
copied it into the program. In the PDF it is a composite font whose codes
are the code points of Unicode themselves: one table sends each code to
its glyph and another says that each code is that character, so any reader
gets the text back. The widths come from the font's own tables, read in
Python. A word of Hebrew or Arabic is written in the order it is seen,
since the readers turn it back. The words of a page turned a quarter had
been stretched across instead of along; they now have their length. All
this came out as 1.30.0.

125. Ideas from the second survey
---------------------------------

I chose four ideas of the second survey. The first, from cpdf: the
bookmarks written as a text file, one per line, and read back, since a
long outline is typed faster in an editor than one bookmark at a time. The
page is written as the book prints it, its label, because that is what one
copies from a printed contents; `@N` names the page of the file. When the
file is read back, a bookmark that keeps its title and page keeps its
place on the page and its style, and a corrected title takes the place of
the next bookmark of the same page. The first try lost the bookmarks of
the manual: LaTeX writes them as named destinations, which did not
survive being written again, so every bookmark read back points to its
page. The same is `py-pdftools bookmarks show` and `set`.

The second, from OCRmyPDF's mode `redo`: many downloaded scans carry the
poor text of an old OCR, which py-pdftools left as it was. A page whose
pictures carry only invisible text is now taken for one read before, and
can be read again; its old text is removed first, or the page would have
it twice. A page with visible text is never read. In the OCR panel it is
a box, and `--again` on the command line.

The third, from SumatraPDF: comments of one's own, written once in the
settings, which the right click on a page puts as a note. Marking theses
and papers repeats the same remarks; own stamps were pictures, not text.
The note is added at once, with its text: the usual way of making a note
opens a field to write it, which here has nothing to do.

The fourth, from cpdf and PDFsam: a page of contents made of the
bookmarks, put first, each line a link to its place. The page is laid out
with PyMuPDF in a font of the system that has Greek and Cyrillic (the
PDF's Helvetica would have turned them to dots again), embedded with only
the letters it uses. It is inserted as the page tools insert pages, so the
book keeps its labels, bookmarks and links, and the links and a bookmark
to the contents are added in the same step. Two things needed care. In a
book without labels, its numbers move once the contents are before them,
so they are counted as they will be. In a book with labels, the inserted
page took the label "1" of a range of its own; it has none now.

Meanwhile I wanted a button to clear the recent documents. The
menu File > Open recent already ended with Clear the list, and the
settings had one; the window without a document, which shows the recent
documents as pictures, had none, and has it now, beside their title.
Then Help > What's new, which shows the changes of the latest versions.
The changelogs are at the root of the project, which is not installed, so
the package carries copies of them, and a test fails if a copy falls
behind its changelog. All this came out as 1.31.0.

126. The small ideas of the second survey
-----------------------------------------

Then came all the very small and small ideas of the second
survey, some thirty, each made and committed on its own. The first, from
SumatraPDF: Tools > Count the words, for the selection, the page and the
document, since abstracts and students' papers have limits of words.

The continuous integration of 1.31.0 found that the contents page failed
on Windows: the page tools keep a PDF they insert from open until the
document is saved, and Windows will not remove a file held open. The
temporary file is now let go once the document is saved.

From GNOME Papers came two lines of Document properties: the paper's name
(A4, US Letter, landscape), with each size and how many pages have it when
they differ, which finds the one odd page of a scan; and the licence the
document declares in its XMP, as articles of open repositories do.

From SumatraPDF again, the form fields outlined on the page, beside the
links and the pictures of Okular's idea, since many forms draw their fields
as a line or not at all.

Then I wanted OCR again to be forced on pages with visible
text. Their text cannot be taken out without what it shows, so, as
OCRmyPDF's `--force-ocr` does, each such page is first made a picture of
itself at the resolution of OCR, keeping its annotations and fields over
it, and read.

From cpdf, the pictures with their resolution as placed: the width in
pixels over the width in inches of the place they take, measured along
the picture, so that a turned one is right too.

Then File > This file, from SumatraPDF: the next or the previous PDF of the
folder, in the natural order of their names; Rename, after which the
document stays open where it was, its annotations kept apart, its place and
its entry among the recent documents following it; and Move to the trash,
which opens the next PDF. The file menu was full, so these went into a
submenu with Open the folder it is in.

From Stirling-PDF, a name that says something: articles downloaded from
journals are called download (3).pdf or 1-s2.0-S0010482518-main.pdf. When
the name has no word but such empty ones, Save as, the copies and Rename
propose the document's title, without the Microsoft Word - and the
extension some titles carry, or else the largest heading of its first
page; a good name is left alone.

From Papers too, the branches of the bookmarks left open are kept for
each document and opened again; a change of the document, which makes the
tree anew, keeps them as well. Its first try lost them during a change:
while a working copy loads, the window names that copy as its file, and
the tree took it for another document.

Then came Settings > Keybindings, and Delete to delete
the pages chosen in the thumbnails. The keys of every command could
already be changed, in a tab of the settings, so the new command opens
them there. Delete belonged to the annotations, and its action is off
when none is chosen; the list of thumbnails takes the key first while it
has the focus, as it did Ctrl+A, and asks before deleting.

From SumatraPDF, the pages side by side read right to left: each row
mirrored, the first page on the right, and the arrow keys turning the
other way. Placing it showed that Outline the form fields had gone to the
top of the View menu, not into Page layout with the other outlines; both
are there now.

Also from SumatraPDF, pages at one width, for scans whose pages differ a
little: a page wider or narrower than most is scaled to their width, and
drawn at that scale, its tiles too, so that it is as sharp as the others.
Only those pages are touched; everything on them, words and annotations,
goes with them, being part of the page's item.

Then the page boxes outlined in the view, as SumatraPDF does: only those a
page declares, and the paper's only when it is larger than what shows;
PyMuPDF gives them from the corner of the paper, and they are moved to the
corner of what shows.

From Stirling-PDF and pdfcpu, the form fields locked or unlocked in a copy,
and from Stirling-PDF a copy without its digital signatures, written
whole: an incremental save would keep the signed revisions. PyMuPDF's
widgets did not write the read-only flag, so it is set in the field's
object itself, or in its parent when the box is only a part of it.

From pdfcpu, a form filled once for each row of a table, for certificates
or letters to a list of people: each copy named after a column, a name
that comes twice numbered, and all of them in one file only flattened,
since copies of the same fields in one file would share their values.

From cpdf, four changes of a copy for printing, in one dialog: the page
boxes drawn, a draft whose pictures are crossed boxes, thin lines made
thicker and the text in black. The text and the lines are changed operator
by operator in the content of the pages and of the forms they reuse. Text
was the delicate part: a colour set inside a text object stays after it,
so the colours in effect outside the text are put back at its end, or the
drawings after it would have turned black too.

The thin lines of the view, as SumatraPDF shows them: MuPDF has a least
width for lines, which travels with the levels of antialiasing to the
processes that draw the pages and to the window's own drawing.

Then the pictures hidden in the view, as SumatraPDF hides them. MuPDF has
no hint to leave images out when it draws, so the processes that draw keep
a copy of the document whose pictures are emptied page by page, as they
keep one without annotations; the window, drawing by itself, empties a copy
of the one page.

From SumatraPDF, a picture copied in another program pasted as a stamp.
The annotations the program copies are on the clipboard too, so Ctrl+V
pastes a picture only when another program copied last, which Qt knows
(the program no longer owns the clipboard).

From Papers, the misspelt words of the long fields of a form underlined,
with the same highlighter as the annotations.

From SumatraPDF, an area framed with Picture of an area printed alone,
fitted to the sheet: it is drawn at the resolution that fills the sheet,
up to 1,200 dots an inch, so a small table comes out sharp.

From Stirling-PDF, pages chosen by what they hold, in the thumbnails, so
that Delete removes the blank backs of a scan at once. A blank page here
has no text and hardly any ink: the test of OCR, which only skips what is
not worth reading, let a page of one line pass.

From OCRmyPDF, a mark of how well each page was read, to find the bad
pages of a long book without reading it all. OCRmyPDF counts the words
found in a dictionary; here it is the share of words Tesseract read with
confidence, which needs no dictionary of the language, and the pages read
poorly are chosen in the thumbnails, where Read again takes them.

From PDFsam and cpdf, the names of the parts of a split from a pattern,
with the original's name, the part's number, its pages, its first page's
label, its bookmark and the date; two parts with the same name are still
numbered apart.

From PDFsam's merge, four options of Combine files, for printing a bundle
of papers for a committee: a blank page after a file of an odd number of
pages, the name of its file at the foot of each page, every page as wide
as the first (its content scaled, its links, annotations and fields with
it, on pages whose paper begins at its corner), and the form fields of
each file renamed apart, since two copies of one form would share their
values.

From pdfcpu and cpdf, the rest of how the file opens: the panel shown,
the document's title in the window bar (which the accessibility check
already asked for), the window fitted to the page, the direction of pages
side by side, and the bookmarks open down to a level. As the layout and the
page, each is written only when it changes, so what the program does not
know of the viewer's preferences stays in the file.

From KOReader's vocabulary builder, the words looked up: each word looked
up on the web from the selection is kept with the sentence it was in (the
sentence of its paragraph that holds it), the document and the page, in
a file of the configuration folder. Tools > Words looked up lists them, to
review the vocabulary of a reading, opens each where it was, and exports
them as CSV or as flash cards for Anki. Writing it, I found that the
double click of the list of pictures called a method the window does not
have, and fixed it.

127. The interface, from a third survey
---------------------------------------

The third survey of the programs in `local-only/` looked only at the
interface: how commands are found, how the program answers, the keys and
the mouse. Before choosing among its ideas, I fixed five things it found
wrong. The first was the tabs: a tab whose document had changes not saved
looked like the others, because the window marked itself as changed with
Qt's `[*]`, which tells nobody, and the tab copied only its title. Now the
window tells its tab when that changes, and the tab shows an asterisk, as
in Okular. A middle click closes a tab, and the tab's menu can close the
other tabs or those to its right, as in Calibre's editor.

The second was Settings > Shortcuts. In 1.32.0 its list held only the
tools and a few actions of annotation, though the notes of that version
said every command. Now every command of the menus is there, with its
place in them, as in calibre's list of shortcuts: the keys changed are kept
in a table of the configuration file, only those that differ from the
program's, and given to the actions when a window is built and when the
settings are applied. A key shared with another command turns red as it is
typed. Some keys are shared on purpose by actions of different modes (F5
is Revert, and Preview in Impose), so OK refuses only a clash in which a
key changed takes part.

Meanwhile I found that the program, started from the menu of the desktop,
did not see my LaTeX, though `which pdflatex` found it in a terminal. TeX
Live was in `/opt/texlive`, and only the configuration of Fish put it in
the PATH; the desktop session never reads that file, and Bash, the login
shell, does not know it. At the start the program now adds TeX Live's usual
folders and those found the time before, and then, in another thread, asks
each shell installed (Fish, Zsh, Bash) for its PATH, reading what each
prints between two marks, past any greeting. What is new goes at the end
of the PATH, so the system's folders keep their place, and it is kept in
the configuration folder for the next start. Asking the three shells takes
about 190 milliseconds, in the background (core/searchpath.py).

The third was the manual, which said twice that pages could be dragged in
the thumbnails. They cannot: the panel lays them out fixed. The manuals now
name the two places that take a drag, the list of pages of Foliate and the
page sorter; dragging in the thumbnails themselves stays among the ideas of
the survey.

The fourth was small: By name, in New PDF from images, sorted the names as
text, so a scan_10 came before a scan_2, as PDFsam avoids with its
numerical order. It now sorts with the key the folder's PDFs already had,
which reads the numbers in a name as numbers.

The fifth: splitting a document, or exporting its pages or pictures, into
a folder that already had files of those names wrote over them without a
word. Now the program asks, as PDFsam does, whether to replace them, to
give the new ones a free name (name (2), name (3)...), or to skip those
already there. Keep both is the default, so that Enter never loses a
file. The names of a split are known before it is written; those of the
pictures depend on what the document holds, so the choice goes down to
the function that writes them.

A document made a PDF by Pandoc was offered to be saved in the last folder
used, often far from the Markdown or Word file it came from. The PDF is
now offered beside the original, in its folder and with its name, and
another place can still be chosen in the same dialog.

After 1.33.0, the tests failed on GitHub, where they all run in one process,
and passed here, where each file has a process of its own. Two only looked
at more than their own: one wanted the whole cache of source PDFs empty,
another counted the pages drawn by windows that earlier tests had left; now
each looks at its own files. The third was a real fault on Windows: Rename
failed there, since a file held open cannot be renamed. The document is now
let go before, and the rename is tried again for a moment, as saving over a
file already was.

128. The interface, the small ideas of the third survey
-------------------------------------------------------

Then came the very small and small ideas of the third survey, each made and
committed on its own. The first, from Okular: the zoom box showed a
percentage even while a fit held, so nothing said whether resizing the
window would fit the page again. It now shows the name of the fit, the menu
ticks it, and the percentage goes to its tooltip; Enter on that name keeps
the fit, instead of being refused as a number.

The second, from GNOME Papers: the panels Bookmarks and Annotations were
blank when the document had none, which told nothing of what goes there. A
grey line over the empty list now says how to fill it, with the keys of the
moment (they can be changed), and goes when the list has something
(gui/emptyhint.py).

The third, from calibre and Skim: a colour chosen with Other colour… was
lost when the program ended, since Qt keeps the custom colours of its dialog
only while it runs. Every colour dialog of the program now goes through one
function that gives the dialog the colours picked before and keeps the one
chosen, and the colour menus offer the last four.

The fourth, from PDF4QT: the passwords of Protect were typed blind, twice,
with nothing to say whether they were worth much. A bar under each now gives
a rough strength as it is typed, from its length and the kinds of characters
it uses, less when it repeats them, and an eye in the field shows what was
typed in both fields of that password. The eye needed two icons of the
program's own, for themes that lack them.

The fifth, from Sioyek and SumatraPDF: most mice have two buttons on their
side, Back and Forward, which did nothing here. One filter of events, for
the whole application, now takes them over any part of a window (the pages,
a panel, the thumbnails) and gives them to the history of jumps, as Alt+Left
and Alt+Right.

The sixth, from Okular and SumatraPDF: of several files dropped on the
window only the first opened, and the Open dialogs took one file, though the
program has tabs. Now the first opens in the window, as one file always did,
and each of the others in a tab of its own beside it, in order; a file that
cannot be opened leaves no empty tab behind. Open in a new tab took only PDF
files; it takes now everything the program opens.

The seventh put the page within reach of the keyboard. Nothing took the
keyboard to the box of the page; View > Go to > Go to page (Ctrl+Alt+P,
since Ctrl+L turns pages and Ctrl+G groups annotations) does now, its text
chosen, as SumatraPDF's, or asks in a small dialog when the toolbar hides
it. The box learnt from KOReader to take +5, -5 and 40 %, and from Evince to
go to a bookmark whose title holds the word typed, offering the titles as
one types; from Okular, the wheel over it turns pages. Digits typed over the
pages are left for the colours of the palette.

The eighth, from Okular, Zathura and four of the others: on a laptop,
pinching the touchpad did nothing, and Ctrl with the wheel was the only way
to zoom by hand. The pages take now the touchpad's native gesture (sent on
macOS and on Wayland) and the pinch of a touch screen, which Qt gives only
to a surface that asks for it. Each step zooms at once about the fingers,
without the animation of the wheel, so that the page follows the hand.

After the PATH of the shells, the outside programs got a page of their own.
The system check did not look for LaTeX at all, and nothing let one choose a
second installation of a program. Every lookup of an outside program now
goes through one module (core/programs.py), which takes first the path set
in Settings > Programs and else the names of the program in the PATH; the
page shows in grey the one each field would use when empty. The system check
says where LaTeX and the smaller programs were found, and warns of a path
set where there is no program. The lookups that were kept for speed are
forgotten when the page changes. The check also learnt that three settings
are tables or lists (the keys of the commands, the colours picked, the
programs), not texts.

The ninth, from Okular and Xournal++: a straight arrow, a square box or a
true circle were hard to draw by hand, since the drawing tools paid no heed
to the keys held. Shift now makes a box square (a circle, with the ellipse)
and keeps a line at steps of 15°, its length kept; Ctrl draws a box from its
centre. A line takes its end from where the button is let go, not from the
last move, so the step is applied there too.

The tenth, from Skim and calibre: the colours of the palette carry meanings
(yellow important, green definitions), but marking a word as a definition
took the tool, its menu of colours, and the drag again, since choosing the
tool threw the selection away. With text selected, the key of a markup tool
now marks it at once and leaves the tool as it was; 1 to 9 highlight it in
that colour of the palette, which has nine; and the small toolbar of the
selection shows the nine colours too.

The eleventh, from Xournal++: Undo said only how many steps there were, and
taking back a change on a page out of view seemed to do nothing. The History
panel already worded each step; Undo and Redo use those words now, in the
menu and their tooltips, the status bar says what was done, and the
annotations brought back are shown on their page for a moment.

The twelfth, from GNOME Papers and calibre: annotations deleted with Delete
went without a word, and pages were deleted after a question whose text
already said that Undo brought them back. I kept that question, since I had
wanted it when Delete came to the thumbnails, and added after every deletion
a notice over the pages that says what went, with an Undo button. It takes
back that step only: if something else was done since, it says so rather
than undo the wrong thing. The notice (gui/notice.py) is the one the next
idea uses too.

The thirteenth, from PDFsam and Stirling-PDF: every copy the program writes
ended with a line in the status bar, gone in eight seconds, and nothing to
reach the file. Some thirty places that write a file now go through one
method that says it in the same notice, with Open in a tab, for a PDF not
open already, and Show in the folder. Saving the document itself kept its
plain line: a notice at each Ctrl+S would be a nuisance.

The fourteenth, from Okular: the tools hide gestures no one finds alone (Alt
and a drag for a column, Space for the Hand, a box dragged with a note,
Shift and Ctrl while drawing). The first three times a tool is chosen, a
line over the pages now says them. The tips of the modes are off at first,
as I chose long ago, and these go with them: the same setting turns both on.

The fifteenth, from Okular and Xournal++: the colour of the next mark was
seen only after it was made, and every drawing tool had the same cross for a
pointer. Each tool's button now has a stripe of its colour, drawn by a small
icon engine over the theme's icon, so that the icon still follows the theme;
the pens' pointer is a dot of their colour and width at the zoom shown, and
the eraser's a ring of its real size.

The sixteenth, from Papers, Evince and Sioyek: the manual was thorough but
could not be reached from the program, which did not even carry it. The two
manuals now go with it, made smaller by the program's own Smaller copy (from
7 MB to 1.5 MB each, their pictures at 150 dpi), and Help > User manual
opens the one of the interface's language in a tab; Shift+F1 opens it at the
section of the mode in use, found by its place among the bookmarks, the same
in both languages. The copies are made again only when the manuals change
their pages, so that the repository does not grow at each commit.

The seventeenth, from Okular and Papers: a document with attached files,
layers or a signature said so, if at all, in a line of the status bar, and
nobody learnt of panels they had never opened. When it opens, a notice now
names what it holds that a hidden panel would show, with a button to open
each, and Validate… for the signatures, whose checking takes a moment and so
is left to be asked for; it is shown once a session for each file.

The eighteenth, from SumatraPDF: a PDF opened from a mail attachment, from
the browser's downloads in /tmp, or an attachment opened from another PDF
lives in a folder the system may empty, and the annotations saved in it go
with it. The notice of the opening now warns of it first, with Save as…

The nineteenth, from Stirling-PDF, PDFCraft and Sioyek: the command palette
found a command only by the words of its menus, so that merge, compress or
unlock found nothing, and in Spanish the English name did not help. It now
looks also through other words for the commands most sought, in both
languages, and through each command's English name, taken from the
translations themselves; the commands run last come first; and those that
cannot be used now, which it hid, are listed in grey and say why, so that a
search is never answered with silence.

The twentieth, from PDF Arranger and Stirling-PDF: the thumbnails chose
pages by what they held, but not by their number. Choose the pages takes now
the odd ones, the even ones, the others, or a list in which ! leaves pages
out (1-20, !5-7), read by the parser of the page lists that the rest of the
program uses; and the status bar says which pages are chosen whenever there
are several.

The twenty-first, from Stirling-PDF and PDF Arranger: in the page sorter, a
mistake could only be undone by As it was, which threw away everything, and
only the slider changed the size. The sorter keeps now its arrangement after
each change, so that Ctrl+Z and Ctrl+Shift+Z go a step at a time; Alt+Up and
Alt+Down move the pages chosen, as in Foliate's list; and Ctrl with the
wheel changes the size, there and in the thumbnails, the sorter's kept for
the next time.

The twenty-second, from PDFsam: the list of Combine files had no sort and no
total, and a long list was put in order a step at a time. It has now To the
top, To the bottom and By name, with the natural order of the fourth fix,
shared with the list of pictures; the total of pages the PDF will have; Add
the documents open, which takes every document of the windows and tabs; and
what keeps the PDF from being made, now in red.

The twenty-third, from calibre and Skim: three hundred places found in a
long book, in one flat list, said nothing of where a word gathers. In a
document with bookmarks, Search results puts each place under the chapter it
is in, found with the same function that names the chapter in the status
bar, with how many there are; the first chapter is open and the others
folded. A document without bookmarks keeps the flat list.

The twenty-fourth, from Sioyek, SumatraPDF and Evince: in a long book, where
one was meant the bookmarks panel open, and the status bar had only passing
messages. Its right end says now always the chapter, the page of how many
and how far into the document, the chapters read once and again when the
bookmarks change. And the window bar shows the document's title when the
file asks viewers to (as Initial view can set it), which this program itself
had not done.

The twenty-fifth, from KOReader and SumatraPDF: the recent documents showed
their first page, title and author, but not how far they had been read,
though the place of each was kept. Each shows now the page it was left at,
of how many, and a thin bar along the foot of its picture; and its right
click pins it to the top of the list, where it stays while others come and
go.

The twenty-sixth, from SumatraPDF: reading the lower half of each scanned
page, zoomed in, needed a scroll after every page turn, since Next page
always showed the top of the next. A setting of Documents makes it keep the
place instead: the corner of the view is taken on the page left, and put on
the page come to.

The twenty-seventh, from Okular and Evince: printing always fitted each page
to the sheet, with the annotations, and forgot the printer each time; a
landscape page on a portrait sheet was only shrunk, as an old note in the
code said. The print dialog has now a tab of its own, with the annotations
or not, fitted or at the pages' actual size, and landscape pages turned to
fill the sheet; the printer, its colour and its two sides, and these
choices, are kept for the next time.

The twenty-eighth and last, from PDFsam: the Split dialog had four fields
one under the other, and the first one filled won without a word. Each way
of splitting has now its button, and only its field is on; the folder has
Choose…, the names an Insert menu of their fields; and a line under them
says the names the parts will get, worked out as they are chosen with the
same functions that write them, but for the split by size, whose parts are
measured only as they are written.

129. Codeberg through its API
-----------------------------

Releasing 1.33.0, the tool for Codeberg, tea, timed out again and again on
the handshake of TLS, gave JSON whose keys were broken ("tag-_name"), and
could not replace a file, so that a file had to be deleted first. The release
script reaches Codeberg now through its API, with a small script of its own
(tools/codeberg.py, the standard library only): it says whether a release is
there, makes one with its notes and files, and attaches files, replacing
those of the same name; each request is tried again for a while if the
network fails. The token is that of tea's configuration, or CODEBERG_TOKEN.
Tests check what it would ask, with the network replaced.

130. More of the third survey
-----------------------------

Then came three more ideas of the third survey. The first, from PDFsam,
calibre and PDF4QT: the dialogs of copies and exports started from the same
values every time, so that one who always exports at 300 dpi in grey set it
again each time. One helper, called at the end of each dialog, takes its
check boxes, lists and number fields as they are, as the usual ones, puts
back those of the last time, keeps them with the dialog's size when it is
accepted, and gives it a Defaults button. The fields of text are left out,
since pages and paths belong to each document, and so are the choices that
depend on the moment, as the pages chosen in Crop, or OCR where it is not
installed.

The second, from Skim and Xournal++: the colours of the palette, which carry
meanings, were two clicks away, behind a tool's menu, and the width only in
a dialog. Annotate has now a toolbar with the nine colours and three widths:
a click changes the annotations chosen, or, with none chosen, the tool in
use, for its next ones.

The third, from SumatraPDF and Xournal++: full screen meant the
presentation, one page at a time, without scrolling, selecting or
annotating. View > Full screen for reading (Ctrl+F11, beside F11, the
presentation, which stays) hides the menus, the toolbars and the status bar,
and leaves the pages with every tool; Alt alone shows the menus, and Escape,
when nothing is chosen nor being written, or Ctrl+F11 again, brings back
what was shown.

Full screen (F11), the presentation, could not zoom: a small figure or a
footnote on a projector stayed small. It zooms now with Ctrl and the wheel,
about the pointer, and with Ctrl++, Ctrl+- and Ctrl+0; the page is drawn
whole at the zoom, three times the fit at most, and the screen shows the
part at hand. Zoomed in, the wheel and a drag move about the page, a click
still turns it (on letting go, so that a drag is not taken for one), and the
next page keeps the zoom, from its top.

File > Quit ended the program running in the background too, with its tray
icon, so the next document had to wait for a full start again. Now it closes
the windows only, and the program goes on waiting in the tray; the tray's
own Quit ends it. A setting in Settings > General, 'File > Quit also ends
the program in the background', gives the old behaviour back.

Then I found that Ctrl+Q did nothing in a window of tabs with no document
open. The keys of a tab act only where the focus is, inside it; an empty tab
hides its page and shows the start screen, so the page could not take the
focus, and it stayed on the window of tabs. Now the focus goes to the start
screen's list, or to the tab's own window when the list is hidden.

The animated zoom looked jaggy. Each frame took under 5 ms, so speed was not
the cause. A trace of one step, frame by frame, showed the shape of the
animation was: 160 ms with an OutCubic curve did nearly a third of the step
in the first frame and crawled at the end, so a step looked like a jump. It
now lasts 220 ms with an OutSine curve: some fifteen frames, none above an
eighth of the step, slowing evenly to the end. A test checks the shape of
the curve, not the timing, which a busy machine spoils.

131. A fourth survey: the medium ideas
--------------------------------------

Then came the medium ideas of the survey of the interface, one at a time.

The first was dragging pages in the thumbnails. The list of pages of the mode
Foliate and the page sorter already took drags, through a list of their own
(PageList), and the window had the methods that move pages and insert dropped
files; the thumbnails were a plain list, laid out fixed. Now they are that
same list. Its own drop marker, a line between two thumbnails, replaced Qt's
frame around one, which did not say on which side the pages would land; with
several columns the line stands upright, and the half of a thumbnail that
counts is the left or the right. Two things came up. Qt's static movement,
which keeps Qt from moving items by itself, also switches dragging off, so it
is switched on again after it. And the pages moved were chosen again in
Foliate's list, which is empty outside that mode, so a drop in the thumbnails
failed; they are now chosen in the thumbnails, which pass the choice on. A
drag from somewhere else, another list or another program, is refused unless
it brings files. When the panel is wide, the thumbnails are laid out in
several columns, by rows; this idea came from PDF Arranger, whose drag of
pages works the same way.

Next, pages copied from one document to another. Copy in the thumbnails
writes the chosen pages, with their annotations, to a PDF of their own in
the cache folder (py-pdftools/clipboard, beside the working copies and not
among them, whose cleaning would remove it), and puts its path on the
clipboard in a format of the program, with the file's address too, so that a
file manager pastes it as a PDF. Paste in another document's thumbnails
inserts that file's pages after the chosen page, as a dropped file is
inserted. Qt's lists take Ctrl+C for themselves, copying an item's text, and
Copy is switched off while no annotation is chosen, so the list of pages
copies and pastes its pages itself. A drag from another document's list
copies its pages through the same kind of file, and never removes them from
where they were; a tab bar brings a tab to the front while pages are dragged
over it. PDF Arranger copies pages between its windows in the same way.

Long work came next: until then its dialog showed a bar that only went back
and forth, and only the redacted copy could be cancelled. A small module,
core/progress.py, now takes a report of each step of a job (3 of 40, and the
file or page being done); the jobs call it in their loops without taking
anything new, and where nobody listens it does nothing. The job runs in a
process of its own, so its reports go up a second pipe, at most twenty a
second and the last always, and the dialog turns them into a bar and a
count. Recolouring and books opened as PDFs are one call of MuPDF each, with
nothing to count: they keep the moving bar. Cancel stops the process at
once, and a first version removed the file the job writes. That was wrong: a
smaller copy may be saved over the document itself, and the jobs write a
temporary file beside the target and replace it only at the end, so the
target is the original until then, and the temporary file is what is left.
Cancel now removes the target only when it was not there before the job, and
the temporary files that appeared beside it during the job. The idea came
from PDFCraft's notice of progress.

Then the dialogs of Crop the pages and Another PDF over or under got a
preview of the page in view (gui/pagepreview.py). For the crop, the box
comes from the same functions as the cropping itself, and the ink of each
page is measured once and kept, so that changing the margin around it costs
nothing; one box around the content of hundreds of pages would mean
measuring them all at every change, so past sixty pages the preview measures
only the page in view, and says so, while OK still measures them all. The
edges of the box can be dragged: that writes the margins they leave in Take
off these margins. For the other PDF, the preview runs the very operation of
OK on a copy of the document in memory, for that page only, and draws the
result: what is shown is what will be made. PDF Arranger's dialog of crop
and Stirling-PDF's crop area were the models.

After that, what is dropped on the window does what the place suggests. A
PDF dropped on an open document used to replace it, after asking about what
was not saved; now a question offers three things: open it in a tab, insert
its pages after the page under the pointer (found as a click finds it), or
combine it with this document, in Combine files with both already in the
list. The question waits until the drop is over, so that the file manager is
not left holding the drag. A picture dropped on a page becomes a stamp
there, centred where it was let go and kept inside the page, through the
same code as a picture pasted from the clipboard. Skim and PDF Arranger do
the like with what is dropped on their windows.

Settings, with ten tabs, had grown hard to search, so it got a box that
finds a setting. A setting is a row of a form (its label and its field, with
the field's text and tip) or a box, button or text outside the forms; those
without every word typed, accents and capitals left aside, are dimmed with
an effect of opacity, which leaves them usable, and the tabs with none are
greyed. If the tab shown has none, the first that has one comes forward,
scrolled to it. The command palette lists the settings too, once something
is typed, so that the palette's first list stays that of the commands: the
dialog is built once in each language, out of sight, to read them, and
choosing one opens Settings at its tab with it found. Mapping each box to
its key in the configuration, to switch it from the palette, would have
meant a table kept by hand. SumatraPDF's advanced settings and the search of
Stirling-PDF's settings gave the idea.

The places found got marks on the scroll bar. They are drawn on a
transparent layer laid over the bar, which lets the mouse through, rather
than on a scroll bar of the program's own: the bar has signals connected to
it (the scroll of the wheel stops when its slider is pressed), and replacing
it would cut them. Each place is a fraction of the height of the whole
layout, so zooming does not move the marks; places at the same height make
one mark, and the one shown is drawn last, stronger. They are worked out
once for each search and layout, and follow the button All of the find bar,
as the highlights on the pages do. SumatraPDF marks its scroll bar in the
same way.

The start screen, which showed only the recent documents, now offers what
can be done without one, in a row of buttons above them: open, combine
files, a PDF from pictures, scan, a PDF from a document and the steps run on
several files. Each button runs the command of the menu File, and is greyed
when that command is; the row is made the first time the screen is filled,
since the screen is built before the menus. PDFCraft's start screen has such
a grid of tasks.

The last of these ideas was the password of a protected document. It was
asked in a bare box; now a page over the document area asks for it, with the
file's name, a button to see what is typed, and the error written on the
page itself on the second try. While it asks, the rest of the window is
switched off, as the box, being modal, kept it, and the page waits in an
event loop of its own, so the code that opens the document stays as it was;
quitting the program, or closing the window, ends the wait. The page can
keep the password in the system's keyring, through the library keyring,
which is optional: the Fedora package recommends it, pip installs it with
the extra keyring, and without it the box to remember does not show. The
keyring is asked only once a file turns out to be protected, so opening
other files never touches it; a password kept that no longer opens the file
is forgotten, and the page asks as the first time. GNOME Papers asks for
passwords in such a page.

The release of those ideas failed on Copr: the tests of copying pages
passed, and then the process crashed as it ended, in Fedora 45 and in
rawhide, never on my machine. A container of Fedora 45, with the RPM built
installed in it, showed it every time, and a script of three lines showed
why: Fedora's PySide6 (6.11) crashes as the program ends if the clipboard
still holds data the program put there, while the PySide6 of the project's
own environment (6.12) does not. It was not only the tests: the RPM, which
uses Fedora's PySide6, would have crashed on quitting after pages were
copied. Before ending, the program now takes the pages back from the
clipboard (the file of them stays where it is), and the tests do as well. On
Windows, the same tests looked for the cache folder in XDG_CACHE_HOME, while
there it is LOCALAPPDATA.

132. The last of the surveys
----------------------------

Then came everything left of the two surveys, the larger ideas among them.
The frame of the part in view, drawn over a thumbnail when the page is
zoomed in, could only be looked at. Now it can be dragged, as in Okular's
thumbnails: the view follows, keeping the point of the page under the
frame's centre in the middle. The delegate of the thumbnails, which already
drew the frame and watched their viewport, takes the presses on the frame
before the list can start a drag of pages, so that outside the frame a drag
still moves the pages.

What is chosen on a page can now be dragged out of the window, as in Evince.
A press on the text selected waits: if the pointer moves as far as the
system calls a drag, the text goes out as an ordinary drag; if not, the
click unselects it, as before. The frame of Picture of an area used to
vanish with its menu; now it stays, and a drag from inside it takes out the
picture of the area, drawn as Copy as a picture draws it, both as a picture
and as a PNG file in the cache folder, for the programs that only take
files. The data of each drag belongs to the drag, which Qt deletes when it
ends: the clipboard's, left until the program ended, had made it crash.

Drawing got snapping. Every point drawn, whatever the tool, already went
through one method of the view that kept it on the page; that method now
also moves it to the corner, the middle of an edge or the centre of the
page, of an annotation or of a picture, when one is within eight pixels of
the screen (so the reach in points of the page shrinks as the zoom grows),
and puts a small ring there. The annotations chosen are left out, since they
are the ones being moved or reshaped; the boxes of the pictures are read
once for each page. Holding Alt draws freely, and a setting in Edit >
Arrange turns it off. PDF4QT's snapper and Xournal++ gave the idea.

Two ideas seen in Xournal++ and left aside before came next. The first, the
pen's side button as a tool: it could move the page or make a right click;
now it can also be the eraser, Select, Select text or Highlight while it is
held. The pen turned over already swapped the tool for the eraser while it
touched, and gave the old one back on release; the side button uses the same
swap. The side button pressed by itself, without the tip, is taken, so that
it opens no menu. I could check it only with events made in the tests, not
with a tablet.

The second idea from Xournal++: arranging the toolbars on themselves, not
only in the dialog. Shift and a drag on a button move it, in its toolbar or
to another, with a line where it would go; dropped off every toolbar, it
leaves its own. A plain drag would have clashed with a click, and Alt with
KDE, where Alt or Meta and a drag move the whole window. The move goes
through the same layout as the dialog, so it is kept, and Reset the toolbars
undoes it. A flag that told whether the drag ended on a toolbar was left set
by one drag for the next, which then thought it had landed; the test of
removing a button found it.

Then the first of the second survey's ideas: brightness, contrast and gamma
of the view, for faded scans, as SumatraPDF and KOReader have them. The
sharpness of the text already went from the window to the processes that
draw, and was part of the key of the cache; the three levels ride along with
it, after its own three values, only when they are not the normal ones, so
neither the processes nor the cache needed anything new, and other levels
simply mean other pictures. They are applied last, after the reading
colours, as one table of 256 values through Pillow: the gamma first (above 1
it darkens the greys of faded letters, while the paper stays nearly white),
then the contrast about the middle grey, then the brightness. A small dialog
with three sliders changes them as they move, in every window.

Next, a copy in reading colours, written into the file, as Stirling-PDF
makes one. Rewriting the colours of the content would have meant following
every way a page sets them; instead, up to three rectangles go over each
page with the blend modes of PDF 1.4: Difference with white turns the page
over, Multiply with the colour of the text tints the letters, Screen with
the colour of the paper lifts the black. The first try left the paper
yellow, not black: the paper of a page is not part of its content, so
Difference had no white to turn over; a white sheet under the content gave
it one. The pictures, when they are to keep their colours, are holes in the
rectangles (filled by the even-odd rule). The text stays text and can be
copied; the annotations, drawn over the content, keep their colours; and the
scheme that keeps the hues cannot be made this way, so the copy does not offer
it.

A copy with every font embedded followed, as cpdf's -embed-missing-fonts
makes it, through Ghostscript. Ghostscript's pdfwrite was already driven for
PDF/A, with all its fonts embedded; asked only to embed them, it left the
fourteen standard fonts as they were, because it never embeds the names in
its list NeverEmbed unless that list is emptied. Since Ghostscript writes
the whole PDF again, the copy is compared with the original before it is
kept: the same number of pages, the same text on each (spaces aside, as
Ghostscript may cut the blocks otherwise), the same number of annotations;
if any differs, nothing is saved. What it may lose is given back: the page
labels, the details and the XMP copied over as they are, and the bookmarks
by their titles and pages, since bookmarks point at pages and copying them
across files would have dragged the old pages along.

Run steps on several files got more steps and a watched folder, as Stirling-
PDF's pipeline and OCRmyPDF's watcher have them. Its steps were commands of
the program run in its own process; the copies made since have no command of
their own, so a step can now also be a function of the library, called
directly: crop to the content, grey or CMYK, reading colours, embed every
font, text as outlines, sanitize, linearize, and the document's title,
author, subject and keywords. A password step was left out, since the recipe
file would keep the password as plain text. The watched folder looks every
two seconds while the dialog is open; a PDF is taken once its size has held
still between two looks, its result goes to the output folder and the PDF to
done or to errors, with the reason, as the hot folders of imposition already
did. The first test of $name gave 0, the name of the temporary file a step
works on; the step is now told the original's.

Reading by columns came next, as KOReader and SumatraPDF have it. The XY cut
that already ordered the text by columns gave the columns themselves with a
change: a page is cut into columns at a vertical blank band at least ten
points wide, and into bands across where something spans them, a title over
the columns or a note under them. The first try made a part of every line,
since the page was cut into bands at every line and each band then into its
two columns; consecutive bands of the same kind are now joined first, those
with columns cut together and those without kept as one part. In the window,
each part is made as wide as the window in turn; Page Down goes down it a
screen at a time, then to the top of the next part, then to the next page,
and Page Up the other way.

Then photographs scanned together, split, as Stirling-PDF does it. Each is
found as a patch darker than the light glass of the scanner, on a grid of
the page about three hundred cells long, where a search by hand in Python is
quick enough (there is no numpy among the program's libraries); the dark is
first spread a little, so that the light parts of a photograph stay in it.
Around each patch the rectangle of least area is found by rotating calipers
over its convex hull, so a photograph lying askew is framed as it lies, and
the spreading is taken back off it; then the straightening of
pages/perspective.py turns it upright. The first sizes were twenty-five
pixels too large on each photograph, the spreading not yet taken back.

Signing with a smart card, a USB token or an identity card came next,
through PKCS #11, as Stirling-PDF offers it: the key never leaves the card.
pyHanko signs with it, through python-pkcs11, which is optional and has an
extra of its own, since it is compiled where it has no wheel and the
installers take only wheels; Fedora does not package it, so the RPM cannot
recommend it. To test it, SoftHSM, a card made of software, was put in a
container of Fedora 45, never on this computer: a key and its certificate
written onto it with OpenSC's pkcs11-tool, a document signed, the signature
checked. The test found two things. pyHanko 0.38 chooses the token by a
TokenCriteria, not by its label. And Fedora's Python 3.15 left
concurrent.futures.ThreadPoolExecutor, which it imports lazily, unresolved
in some runs, so that the thread a card signs in could not be made
('lazy_import' object is not callable); before signing, that name is set to
the class from its own module, the very object it would have become. The PIN
is not tried before signing, as the password of an ID file is, since a card
counts the wrong tries and locks itself.

Touch came next, as Okular, GNOME Papers and Xournal++ handle it. Qt's
QScroller, grabbed for touch alone, gives one finger a scroll with momentum,
and the mouse stays as it was; a quick stroke sideways, measured by hand
from the touch events, turns the page when one page is shown at a time.
While the pen is near the screen, touches are dropped and the scroller let
go, so that a palm resting on the screen moves nothing. Qt tells only the
application when the pen comes near; one filter of the application, shared
by every window, listens for it, since a filter for each window would see
every event of the program once more. With no touch screen here, the tests
make the events themselves.

A copy for a small screen followed, as KOReader makes one. KOReader cuts out
the lines of a page as pictures, with k2pdfopt; a document with text can do
better: its blocks are read in the order of the XY cut, the lines of each
joined into a paragraph (a word cut at the end of a line joined again),
titles told by their size, and the whole set again by MuPDF's own layout
(pymupdf.Story) on pages the size of the screen, so the copy is text that
can be searched. Running heads and page numbers are left out: the texts at
the top and foot of the pages that come back on many of them, digits aside,
and any bare number there. The first copy kept a page number and broke a
paragraph at every page; a paragraph that ends without a stop, followed by
one that begins in lowercase, is now one. Justified text in so narrow a
column spread its words; it is set flush left. A scanned book without text
goes to k2pdfopt, if it is installed, or is sent to OCR first.

Forms could be filled, exported, locked and flattened; now new fields can be
made, as pdfcpu makes them. The panel's Add a field offers the kind, a box
is dragged on the page as for a new link or a visible signature, and a short
dialog asks the name, the choices and the tip; PyMuPDF makes the field, as a
step of the history. Radio buttons of one group share a name, each with its
value; a date is a text field with the scripts of the format that PDF
viewers understand. PyMuPDF wrote only the script that shows a date, in the
field's parent, not the one that checks what is typed; that one is written
beside it. A box on a turned page is turned back to the page's own
coordinates first.

133. A mode to edit the PDF itself
----------------------------------

Then I wanted the pages themselves to be edited: their text, their pictures,
as a PDF editor does, in a mode of its own. PDFCraft, written in Rust, was
read for the way: it rewrites only the content of the line edited, keeps the
line's own font where it has every letter, and falls back otherwise. The way
taken here is simpler and leans on MuPDF. The block clicked is read from the
page (its text, size, colour, font, alignment, whether it is a paragraph and
the distance between its lines); its text is taken out of the page by a
redaction that touches only text, so that pictures and drawings under it
stay; and the new text is set in its place by MuPDF's layout, in the same
box, down to what follows it, with the block's own font carried in from the
file.

The first tries showed what a reused font hides. The words came out joined:
a font of LaTeX has no space with any width, and MuPDF's layout ignores
word-spacing, so each space is written in the fallback font, the words still
in their own. Then “offer” came out “oer”: the layout forms the font's
ligature of ff, and in a subset that glyph is there but empty; the second
letter of each such pair, put in a run of its own, keeps the letters apart
and the text clean (a zero-width non-joiner did the same on the screen, but
stayed in the text, so that a search for the word missed it). Text in a font
that lacks a letter, or is not in the file, takes a font like it, and the
status bar says so. New text and pictures are written into the pages; Select
objects, which already moved, resized, replaced and deleted pictures, joined
the mode, with turning and flipping added; and links and the document's
properties are in its menu. Each change is a step of the history. The mode
has Ctrl+E: Ctrl+7, the next number, was the fit of the visible content.

The test of pinching, which had failed on every run on macOS since it was
written, always by 49 pixels upwards, the zoom itself right, may have been
the test's own fault: its event gave as its place in the window the place in
the view, and the view sits under the toolbars, 49 pixels down; macOS,
unlike Linux, places the event by the first. The test now gives each place
as Qt means it. Only a run on GitHub's Macs can say whether that was all.

134. Installers only when wanted
--------------------------------

Until 1.39.1 every tag started the workflow that makes the installer for
Windows and the disk image for macOS. Each run took half an hour or more,
GitHub often had no Mac free, and most versions changed nothing that
needed a new installer on those systems. Since December 2026 they are made
only for the versions I choose: `tools/release.py --installers` starts the
workflow on the tag of a release that lacks them, waits for it, and signs
what it makes, as before. The tag starts nothing now, and the README and
the manuals say that the installers come with some versions only, and
what to do when a release has none: take those of the latest release that
has them, or install from the source with the scripts of its ZIP.

The last run of the old kind still showed two failures. On Windows, the
copy for a small screen was never saved: MuPDF's DocumentWriter kept its
file open after `close()`, and Windows refuses to move a file held open.
The copy is now written in memory, then to a temporary file put in place
with the module that retries on Windows. On macOS the pinch test was still
off, 51 pixels this time, so the cause of the last stage was not the one.
Reading Qt's source showed it: on macOS Qt turns the touchpad's native
zoom into its own pinch gesture, whose centre point is set only when the
gesture begins, and in the view's coordinates, while the program read it
as a place on the screen. Where the fingers are at each step is in the
gesture's hot spot, on the screen, and that is what the program reads now
on macOS. Touch screens elsewhere keep the centre point, which there is on
the screen.

135. Objects that kept their place in the drawing
--------------------------------------------------

A picture moved with Select objects could vanish. In a page made by Google
Docs the picture sits inside `q … re W* n … Do Q`: a clip cut to its own
frame, set just before it. The move added a `cm` before the `Do` and left
the clip where it was, so the picture went out of its own frame and nothing
of it was seen. Chrome and macOS write their pictures, lines and text the
same way. To measure it I moved every object of four pages, one from each
of those programs and one from Firefox, all others taken out, and compared
the object before and after: the picture of Google Docs, two of Chrome's,
and most lines of the macOS page failed.

PDFCraft has the answer, and I read how it does it. It never moves an
object alone. It finds the object's own scope, the outermost `q … Q` that
draws nothing else, and transforms that whole scope, clips included: a `cm`
just after its `q`, or the `cm` already there changed, so that a second move
does not nest another `q … Q`. That is now how every object moves, scales and
turns. Text with no scope of its own is put inside `q cm … Q`, which cannot
go within `BT … ET`; what the block sets inside and the text after it
relies on (its font, its colours, the leading a `TD` sets) is written again
after the `Q`. Before, text was moved by a `Td` and by shifting its `Tm`,
and could not be scaled; now it can, and it can be turned.

A clip shared with other things stays, as in PDFCraft: a column of text, or
the space within the margins (the macOS page cut everything to them, and
Chrome's page to a border of 29 points). An object dragged out of such an
area would still be hidden. There PDFCraft does nothing; here the object is
drawn again at the front of the page, free of that clip, with everything
else of its state rebuilt, and the status bar says so. Bringing to the
front and sending to the back use the same rebuilding: before, a picture
drawn again lost its clip and its transparency (`gs`); now the clips, each
with its own matrix, the `gs`, the colours, the line and the text state are
set again, and any object, not only pictures, can be moved in the order.
After the change the same measure passed on every object of the four pages
and of a page made by pdfTeX, and no move changed anything else on them.

136. Text edited in its own font
--------------------------------

Edit text changed the font and the size of what it touched. It took the
block out with a redaction and had MuPDF set the new text in its box, by
its HTML layout: the file's font only when it had every letter written, a
font like it otherwise, and a size made smaller until the text fitted. I
measured it on the same five pages, a word changed in every block: the
pdfTeX title went from 14.3 to 7.2 points and its Computer Modern became
Charis SIL, Chrome's text came out at half its size, Firefox's in a font
with no name, and the macOS text vanished.

PDFCraft edits text in the page's content itself, and its code (MIT or
Apache) was ported here, in two new modules. `core/pdffont.py` reads a
font as the text uses it: how a string splits into codes, the width of
each, the letter each shows (its ToUnicode, else its encoding and the
names of its glyphs), and, the other way, the codes that write a new text
in the same font. A subset holds only the letters its document uses, while
its widths and its ToUnicode may still list the others; so a code counts
only if its glyph has an outline in the embedded program. A CFF font keyed
by CID numbers its glyphs by its charset, not by the CID, and MuPDF does not
say how; the charset is read here. `core/textedit.py` follows the text
operators as a reader does (the font, size, spacing, colour, text and line
matrices of every piece), finds the pieces in the block, groups them in
lines, and gives every letter its style.

On OK the new text is compared with the old, letter by letter: a letter
left as it was keeps its style, and a new one takes that of the letters it
replaces. The new text keeps the old lines where the edit left their
beginnings in place, and only the lines whose text changed are written
again, at their own origins, inside `q … Q` at the block's first `BT`. The
pieces of an old line are replaced by a `TJ` holding only their advance,
so whatever the same text object draws after them stays where it was.
Only when a changed line no longer fits does the rest of the paragraph wrap
again. A word the font cannot write goes first to another subset of the
same face on the page (Chrome splits faces in several), then to the
standard font of its family, Times, Helvetica or Courier, bold or italic
as it was. Ligatures are shown as their letters and written back with the
ligature glyph only where the letters alone are missing. pdfTeX separates
words by a gap at the start of the next string; that gap counts as a space.

To check it, every block of the five pages was written again with its own
text: every page stayed the same to the pixel. Then a word was changed in
each: all blocks kept their font and size, except the words with a letter
their subset lacks, which went to the standard font as meant, and a
formula whose symbols no standard font has, which is refused with a note.
Text the page does not draw itself, inside a form, is still set by MuPDF.

137. Text kept within its margins
---------------------------------

Edit text kept its dialog. I tried writing in place, as PDFCraft does: the
block covered by its own place drawn without its text, and a field of its
size and colour over it. In use it did not work well enough (the field's
letters are the screen's, not the PDF's, and they never sit quite where the
page's will), and it was taken out again; the words are still written in
the dialog.

What stayed is the room the text may take, so that it never spills past
the margins. A block's room is found among the blocks of its page: a
paragraph keeps its own width; a line on its own may grow up to the next
block beside it (another column) or the right edge of the page's text; and
no text goes below the lowest text of the page. The writer breaks a word
too long for its line, and a text that would pass the bottom is refused,
with a note, and nothing changes.

The same work showed a hole in the check of glyphs. pdfTeX gives every
code of a subset its width, even those of the letters it left out: "T" was
taken as present in Computer Modern and drawn as nothing. A simple font's
glyph is now looked up in its embedded program too, by its name in the
font's encoding, and only an outline counts.

138. Bookmarks named in their panel
-----------------------------------

Ctrl+B asked for a bookmark's title in a small dialog, away from the
bookmarks themselves, though the panel already renamed them in place. Now
the panel opens with the new bookmark after the one chosen, its title (the
page's, to begin with) open for writing in the tree. The bookmark is
written into the document when the title is closed, whether by Enter or by
Escape, which keeps the title proposed, so that adding and naming is one
step of the history. The page's label is read from the page shown, not from
the field of the page number, which may not have caught up yet.

139. Splitting from anywhere
----------------------------

Splitting a document came with py-foliation: every so many pages, at given
pages, at the bookmarks of a level, or by size, each part with a name of
its own. But it was under Pages ▸ Arrange, in one mode, and easy to miss.
PDFCraft's Split showed what was lacking besides. It splits before the
pages chosen, which is how one marks the parts of a scanned bundle while
looking at its thumbnails, and it says how many top-level bookmarks there
are. So File ▸ New ▸ Split the document opens the same dialog from any mode,
set to split before the pages chosen in the thumbnails when there are some
(the page shown, marked alone, is not taken for a choice); the thumbnails'
right click splits before the pages chosen there; and the field of the
bookmarks' level says how many bookmarks that level has, the way being off
in a document without any.

140. The pages in the Edit menu
-------------------------------

Turning a page, or splitting before it, seemed missing although both were
there: in the thumbnails' right click, and in the menu of the mode
Pages, which only shows in that mode. A command one has to know where to
right-click for is as good as hidden. So Edit has a submenu Pages, in every
mode, filled as it opens with what the thumbnails' right click offers, in
the same order and for the same pages (those chosen in the thumbnails, or
the page shown): both are made by one function now. The one difference is
Ctrl+A: in the thumbnails it selects all the pages, but in Edit it is
Select all, so Select all the pages has no key there.

141. Several bookmarks at once
------------------------------

The panel of bookmarks chose one at a time, so that tidying an outline made
by a program, a dozen entries to delete or to push a level down, took a
dozen rounds of the same menu. The tree now chooses as file managers do:
Shift+click a run, Ctrl+click one more or one less, Ctrl+A all, those in
closed branches too (Qt's own Select all skips them, so the panel opens
every branch first). Delete, the moves, Indent and Outdent, and the styles
act on all those chosen. A move goes in the order that keeps them apart:
from the last when moving down, and none passes over another chosen one.
After a change of the document the tree is filled again, so the places of
those chosen are kept and chosen again, and the same move can be repeated.
Renaming and Point it here still take one.

142. Thumbnails evenly spaced
-----------------------------

Every thumbnail had a cell of the same height, and its picture was drawn
into a box the size of the tallest page, resting on the box's foot. A page
lying sideways, or a narrow one, so left a wide gap over itself, and the
column looked uneven. Now, in one column, the list has no fixed grid: each
cell is as tall as its own page's picture and its label, measured from the
page's size (read once per document, as the pages are laid out), and the
picture is drawn at its own size, with nothing around it. The gap between
two thumbnails is then the same everywhere. With several columns the grid
stays, as its rows must line up.

143. A touchpad that follows the fingers
----------------------------------------

Scrolling with a touchpad still felt jagged, though the wheel had been made
to glide. A touchpad sends its movement both as pixels and as an angle, as
if it were a wheel, and the program left it to Qt, which scrolls by the
angle: a twelfth of a turn makes a step of the bar, so that four pixels of
the fingers moved the page eleven or twelve, three times as far, and the
rounding made the steps uneven. The canvas now scrolls a touchpad by its
pixels, exactly, up and down and across, and stops a turn of the wheel that
is still gliding when the fingers take over. It is slower than before, as
it should be: the page stays under the fingers.

144. The keys of other readers
------------------------------

Whoever comes from another reader brings its keys in the fingers: Ctrl+G
to go to a page in Okular, F9 for the side panel in Evince, F12 for the
bookmarks in SumatraPDF. Every command's key could be changed already, one
at a time; Settings > Shortcuts now has Keys like those of, which fills
the list with the keys of Okular, Skim, Evince and Papers, or SumatraPDF.
They were read from those programs' own sources (Okular's part and shell,
Skim's main menu, Evince's and Papers' accelerators, SumatraPDF's table of
accelerators), not from memory, and given only to the commands that do
the same here. Skim's keys are its Cmd keys with Ctrl; those it makes with
Ctrl and Cmd together have no counterpart and are left out. A key a
profile gives to one of its commands is taken from the command here that
had it, so that no key does two things; the others keep theirs. The keys
of the modes, Ctrl+1 to Ctrl+6 and Ctrl+E, are never touched: so Okular's
mouse tools and SumatraPDF's zooms on Ctrl+1 to Ctrl+3 are not offered.
Zathura was left out: like vi, its keys change their meaning with its
mode, which a single set of window keys cannot follow. The profile chosen
is kept and shown the next time; any key can still be changed after it.

145. Documents open to be read
------------------------------

The window kept the mode it was left in, and a document opened in it took
that mode: a book opened after an afternoon of annotating came up in
Annotate, with its toolbars and its tools at hand, though it was opened to
be read. Now a document opened goes to the mode Read, from any mode. The
same document opened again is another case: Revert, a change made by
another program, a new name given in File > This file all open the file
afresh, and none of them is a new reading, so it stays in its mode. The
old way is kept as a setting, Settings > General > Open documents in: The
mode in use.

146. One arrow
--------------

Three tools pointed with an arrow: Select, for annotations; Select objects,
for the page's own text, pictures and drawings; and Select text. The first
two sat side by side on the bar of Annotate, Select objects again on the
bar of Edit PDF, and Select text on Mouse tools, so that a mode could show
three arrows that looked alike. Now there is one, on Mouse tools, in every
mode: a button with a menu, as Okular's button of the mouse's modes. Its
menu holds the three tools themselves, so their keys (V, Shift+V, X), their
place in the menu Annotate and their check marks stay as they were; the
button takes the icon and the name of the one in use, and a click on it
takes up the last one chosen. The bars of Annotate and Edit PDF lost their
arrows.

147. Scrolling as one likes it
------------------------------

The touchpad, once it followed the fingers exactly, seemed slow to whoever
was used to the old jumps, and the speed of a wheel is a matter of taste
and of the wheel. Settings > Performance has now three values beside the
switch of the animation: the speed of the wheel and the speed of the
touchpad, in per cent of the usual distance, and the glide of the wheel,
how many milliseconds a turn of it takes to arrive (140 at first). The
wheel kept the desktop's distance only while it was animated; without the
animation Qt scrolled it, and the speed would have been lost, so the
canvas scrolls it itself in both cases. A touchpad at a speed other than
100 % keeps the fractions of a pixel for the next movement, so that slow
fingers still move the page. None of the three makes the pages drawn
again.

148. A zoom undone on Windows
-----------------------------

After 1.40.0 one test failed on GitHub's Windows runner only, every time:
the zoom set to 250 % came back as a page fitted. It passed on Linux, also
with the whole suite in one process, as the runner has it. To find the
change that did it, the Windows tests ran on four throwaway branches at
once, at four points between the last version that passed and the first
that failed; the first passed and the second failed, and between them
there was one change: the start screen hiding the thumbnails. A document
opened in place of another leaves the window a moment with none, so the
thumbnails were hidden and shown again, and the view changed width twice;
on the slower runner the second resize came after the zoom was set, and
redid the fit. Now the thumbnails are hidden only once the event is over,
and only if the window still has no document; a document replaced never
touches them, as a test checks with the panel watched for being hidden.

After this, the tests on Windows and macOS no longer run by themselves:
a push to main and the Monday run test on Linux only, and the other two
systems run only when the workflow is started by hand, as the installers
already did.

The same day I went one step further with the installers than in stage
134: no release carries the installer for Windows or the disk image for
macOS any more, not even some of them. The reasons were those of then.
Each build took half an hour or more, GitHub often had no Mac free, and
most versions change little for those systems; making them now and then
still meant waiting on GitHub, and a release that had them beside one that
did not was only confusing. Whoever needs one builds it on that system from
the source, with `tools/bundle-installer.py` (on Windows with Inno Setup,
on a Mac with the tools macOS has), and it carries no signature of mine.
The READMEs, the manuals, `CODE_SIGNING_POLICY.md` and `RELEASING.md` say
so now. Then the code followed: `tools/release.py` lost `--installers`
(starting the workflow on the tag, waiting for it, signing what it made,
copying it to Codeberg), and the workflow lost the job that added the
installers to the release and the steps that sent the one for Windows to
SignPath, with its configuration. It still makes both when it is started
by hand, but only to see that they build; they stay as artifacts of the
run, and the workflow may only read the repository now.

149. More themes
----------------

The program had its own light and dark themes, high contrast, Nord,
Solarized and Sepia; on a KDE desktop, Breeze dark is what most people
already see, and I wanted the program to be able to look the same
without following the desktop. So I added nine more: Breeze and
Breeze dark, with the colours of KDE's own schemes, Adwaita and Adwaita
dark, with those of GNOME, Gruvbox light and dark, Catppuccin Latte and
Mocha, and Dracula. Each is a whole palette, every role of Qt set, as the
others are, so that the desktop's style has nothing to fill in with its
own colours. Only the colours were taken; their projects are now in the
list of third-party software, and Nord and Solarized with them, which had
been left out. The test of the themes checks that the text of each is
legible on its background and on what is selected, by the ratio of WCAG
(4.5 to 1); the blue of Breeze's selection, and that of Adwaita, failed it
under white text, so they are a little darker here, in the same hue, and
three others needed the same. The dark ones take the dark variant of the
icons, as before.

150. The first page sooner
--------------------------

I measured the start again, phase by phase, to the first page of the
manual drawn: some 650 ms. The first measures were wrong: the script gave
the program an empty cache folder, as it must not touch my settings, and
fontconfig rebuilt its cache there each time, which made the first text
field of the window cost 60 ms that nobody pays; with a copy of the fonts'
cache, and of the desktop's kdeglobals for the icon theme, the numbers were
those of a real start. Two things stood out. The first painting of the
window asked the icon theme for some forty names, and twenty-four were
missing in Papirus: Qt looks for a missing name through every theme it
inherits, and then with the name shortened at each hyphen, up to 13 ms
each, 93 ms in all, while a name it has costs 0.03 ms. The names a theme
lacks are now kept in a small file in the cache, under a key made of the
folders of the themes of the chain and the dates of their indexes, so that
a theme installed or brought up to date is asked again. The second was the
processes that draw: they were ready some 150 ms before the first page was
asked for, and then spent 57 ms on it, of which MuPDF's drawing was 5;
the rest was importing what the extras use (the fingerprint, the copy
without annotations, Pillow for sharpening the text) and opening the
document. They import all that while they wait now, and the window sends
them the document to open as soon as it knows it, before the page. The
first page came at about 600 ms instead of 675, in runs alternated with the
version before. Building the window, 130 ms, and importing Qt and PyMuPDF,
some 90, are left as they are: nothing in them was worth its risk.

151. The recent documents, if wanted
------------------------------------

The start screen drew the first page of each recent document, one by one,
on the window's thread, just after the window showed: about 40 ms each, so
that the program was busy for a moment more with each document in the
list. It became a setting long ago, but on at first; now it is off at
first, and an empty window shows only the buttons of what can be done
without a document and a line on how to open one. Turning it off showed
two faults. The new window called the start screen before its menus were
made, and with the recent documents off it asked for the action of the
thumbnails, which did not exist yet: since 1.40.0, whoever had turned the
setting off could not start the program without a document. And the buttons
of the tasks were made at that same moment, when there were no actions to
make them from, so the first window never had them; they are made now
once the menus are there. A test starts a window with the settings as they
come, which would have found both.

152. Copr first
---------------

A release went to GitHub and Codeberg first, and only then to Copr, whose
builds run the tests again on each Fedora. When one of them failed, the tag
and both releases were already out, with a version that Fedora could not
build. The order is now the other way: the files are made and signed, the
source RPM goes to Copr and the script waits for its builds, and only if
they pass are the tag made and pushed and the releases made, first on
GitHub, then on Codeberg. The same order now holds in all my projects.

153. “Línea de comandos”
------------------------

In Spanish, the command line is now “línea de comandos” everywhere, in the
interface and in the documentation, never “línea de órdenes”.

154. GitHub only
----------------

I stopped using Codeberg. The program, its source and its releases are on
GitHub alone; the copy on Codeberg is private now and no longer kept up
to date, and the release script lost its Codeberg steps, with the helper
that spoke to Codeberg's API. Every page that sent people there names
GitHub instead. The same release found a fault in the script that makes
the AppImage: it tries the AppImage once made, from another folder, and
gave it the relative path of `--output`, which was not found there; it
uses the full path now.

155. The links, read faster
---------------------------

Opening the manual still spent some 45 ms reading its annotations, before
anything was shown, and almost all of it went to its 771 links: each was
read with three or four calls to PyMuPDF's xref_get_key, and the first link
that used a named destination had every named destination of the document
resolved in Python, 224 of them, 11 ms. The links are now read with MuPDF's
own calls, through PyMuPDF's lower layer: the link's dictionary once, its
rectangle and its action from there, and a named destination looked up in
the document's name tree only when a link uses it, then remembered. The
manual's annotations are read in 20 ms. That layer of PyMuPDF changes more
between versions than the rest, so anything it fails to read is read the
old way; before the change was kept, both ways read the 3,748 annotations
of sixteen documents to the same results, and a test checks both on a
document made with each kind of link.

156. A PDF from the web
-----------------------

Articles are often found in the browser, and opening one in the program
meant saving it, finding it and opening it. File > Open online PDF takes
the address instead (the clipboard's, if it holds one), downloads the file
into the Downloads folder and opens it; an address on the command line
and a link dragged from the browser do the same. The download runs in a
process of its own, with its progress and a Cancel button, written first
to a temporary file beside the place it goes, so a download stopped
halfway leaves nothing.

A file from the web deserves less trust than one on the disk, so the
download was made careful. Only http and https are accepted, and a
redirection to anything else stops it: Python's urllib would follow one
to ftp. Certificates are checked. Nothing over 2 GB is downloaded, also
when the server did not say the size, or lied. The name the server gives
is cleaned of folders and of characters the file systems refuse, and a
name already taken becomes "paper (1).pdf", as in browsers. The first
bytes must be those of a PDF (or of a book the program opens): most sites
that need a login answer with their login page, and that page, saved as
a PDF, would only give a broken file and a confusing message, so it is
refused and the message says to open the PDF in the browser. The address
is kept with the file, in the same attribute browsers use, and beside it
the address asked for, which a redirection may have changed. These make
the only cache: an address downloaded before finds its newest copy in the
Downloads folder, and the program offers to open it or to download it
again. I wanted no hidden folder of copies, which would grow without
anyone seeing it; a file in Downloads is seen, and deleted, as any other.

Then a setting, off at first, scans the file with ClamAV before it opens:
with clamdscan if ClamAV's service runs (its database is already loaded,
so it takes a moment), else with clamscan, which loads the database every
time and takes some seconds. A file in which ClamAV finds a threat is
deleted, not opened. A file that could not be scanned (ClamAV missing, or
installed but without its database, as it is on Fedora until freshclam
runs) is never taken as clean: it is kept, but not opened, and the
message says why. A test downloads from a small server made for it every
case above; another gives the real ClamAV, where it is installed, EICAR's
test file, which every scanner is made to find.

With this, File > Revert went into File > This file, as the File menu
had its sixteen entries already.

157. Commands of every mode
---------------------------

Help > Find a command listed only what the mode in use showed, so a
command of Annotate could not be found while reading, which is when one
looks for it. Each mode knows its menus, its toolbars and the actions it
enables, and the palette now goes through those of the other modes too,
hidden as they are; each such command says its mode ("Annotate mode"),
comes after those of the mode in use, and, chosen, turns its mode on and
then runs, if it can be used there.

It was made quicker at the same time. Every key typed made again, for
every command, the text it is found by without accents, and the table of
English names, once for each command; that is now made once, when the
palette opens, and a key only compares. The first opening built the
whole Settings dialog to list its settings, some 150 ms; the list is now
kept in the cache, one file for each language, made again when the dialog's
code or the translations change. The palette opens in some 40 ms the first
time (200 before) and 15 after, and a key takes one or two.

That was still slow in use. The palette was a new window at every
opening, and every menu that fills itself when shown was filled again,
"Save a copy" alone 12 ms; and the list made up to 400 rows at every key.
Now each window keeps its palette and shows it again, a menu is filled
only if it is empty, and the list shows the best 80. It opens in some
5 ms after the first time. Escape did not close it: the window's own
Escape, Deselect all, took the key first, so the palette now claims it.

158. A bridge from Firefox
--------------------------

I thought of a whole PDF editor as a Firefox extension, and left it:
Firefox already shows PDFs, fills their forms and annotates them, and an
extension cannot run what py-pdftools stands on (tesseract, Ghostscript,
pyHanko, LaTeX, Pandoc). What was worth making was a way from the browser
to the program. The extension "Open in py-pdftools" (`firefox/`, some
hundred lines of JavaScript) adds an item to the menu of links and a
button for the PDF shown in the tab. It does not fetch the file itself:
it asks Firefox to download it, with the site's cookies, so that a PDF
behind a login, which File > Open online PDF cannot reach, arrives as in
the browser. Then Firefox's native messaging gives the file's path to the
bridge (`core/bridge.py`), a program Firefox starts and talks to through
its standard input and output, four bytes of length and a JSON message.

The bridge is the part that must be careful, since anything Firefox runs
can start it. Its manifest allows one extension only, by its ID. It takes
one kind of message, the absolute path of a file, and the file must begin
as a PDF does: never a command, never an option, never a page of the web.
Its first version also took any document the program opens, and a test
that gave it a text file started a window, as Pandoc reads text: since
then, only a PDF. With the ClamAV setting it scans the file as Open online
PDF does. It starts the window apart from itself, with its output closed
(that output is the pipe of the messages), so that the window that is
open takes the file; the AppImage is started by its own file, as its
mount ends with the bridge. The RPM and the .deb install the bridge and
its manifest for every user; `py-pdftools firefox-bridge install` writes
them for one user, where Firefox looks for them on Linux, macOS and
Windows. Tests speak to the bridge as Firefox does, and check that the
extension's ID, version and texts agree with the program.

Firefox installs only what Mozilla has signed. Mozilla's own tool for that,
web-ext, comes from npm; I wrote the few calls it makes instead, in
`tools/amo.py`, with Python's library alone: a token signed with the API
secret for each request, the `.xpi` sent as an unlisted version (signed,
but not in the catalogue), a wait for the review, and the signed file
downloaded, which must carry Mozilla's signature inside. The release
script does it while it builds, before Copr and GitHub, so that a refusal
stops the release before anything is published; the signed `.xpi` then
gets my own signature and its line in `SHA256SUMS`, as every other file.
The keys are kept in the desktop's keyring, never in a file. A test runs
it all against a small server that answers as addons.mozilla.org does.

159. The window downloads it
----------------------------

With the first version of the extension, Firefox downloaded the PDF and
py-pdftools showed nothing until it was complete. The download could as well
be py-pdftools' own, as in File > Open online PDF, which shows its progress,
can be cancelled and checks what arrives. The difficulty was the logins:
py-pdftools has none of Firefox's cookies, and passing them would mean an
extension allowed to read the cookies of every site, and a session handed to
another program. So the extension now sends the address, and the bridge asks
the site for the first kilobyte only, without cookies. If that is a PDF, the
window downloads it; if it is a login page, or the site cannot be reached
from there, the bridge answers so, and the extension downloads the file with
Firefox, as before, with a notice that says why: when it said nothing, a
members' PDF of TUGboat, which answers 401 without the login only Firefox
has, looked like a fault. A private window always leaves it to Firefox. A
test serves both kinds of address to the bridge, and anything that is not a
web address is still refused.

160. Every PDF
--------------

I wanted the PDFs Firefox meets on its own to go to py-pdftools too, not
only those sent from the menu. Firefox's list of applications for PDF
files offers programs, not extensions, and a program chosen there gets
the file only after Firefox has downloaded all of it. So the extension
got an options page with one setting, *Open every PDF in py-pdftools*.
It watches the answers that tabs receive, and when the headers say PDF
(by the type, or by a name ending in .pdf when the type says only
binary), the address goes to the bridge before the body arrives, and
the tab is sent to a small page of the extension that says so and goes
back. Seeing the answers of every site is a large permission; it is
optional, asked for only when the setting is turned on and given back
when it is turned off, which in the version of the manifest the
extension uses needs Firefox 128. The bridge's first question to the
site now waits twenty seconds at most, since the tab waits for it. A
test runs the check of the headers with node.

161. A blue background
----------------------

After 1.44.0, the space behind the pages was sometimes light blue, in the
windows Firefox started. The bridge on my computer ran the source copy, with
Qt from pip, which cannot load KDE's style: Qt then uses Fusion, reads the
window colour of the dark theme, but makes up its own "dark" colour,
#98acd4, where the RPM's Qt gives #1b1f26. The canvas now takes the
palette's dark colour only if it is darker than the window's, and the
window's colour darkened otherwise. In the same days Mozilla's check of the
extension warned that its declaration of data collection exists only since
Firefox 140, so that is now the version it asks for; and, one version later,
that on Android it exists only since 142, so the manifest gives Android a
minimum of its own. And the dialog of a download said its count twice: the
dialog adds "120 of 800" to every report, and the download's report was "120
of 800 KB". A report that already begins with the count is now shown alone;
and one without a total, as a download whose size the site does not say, is
shown too, where before the dialog said nothing.

The RPM's bridge, the first time it really ran, made the window abort
before it was drawn. The RPM starts Python with `-sP`, so that the
packages I keep in `~/.local` with `pip install --user` stay out of it;
the bridge kept the options, but started the window as plain `python3
-m py_pdftools.gui`, and that Python took the system's PySide6 6.11 and
the shiboken6 6.12 of `~/.local`, which cannot work together. Every
Python the program starts now carries the options of the one running it
(`programs.python`), and a test starts the bridge with `-sP` and looks
at the window's command.

162. Rename from the tab
------------------------

I asked for a command to rename the file that is open, and it was there
already, since stage 126: File > This file > Rename, which keeps
the document open and takes its annotations apart, its place and its
entry in the recent documents with it. Only it was hard to find, two
menus down. It is now also in the menu of the document's tab, beside
"Open the folder it is in", without a key of its own; a test renames a
file from there.

163. PDF/A and PDF/X said
-------------------------

The program could make a PDF/A or a PDF/X, but opening one, nothing said
what it was, not even Document properties. A file claims a standard in
its XMP metadata: pdfaid:part and pdfaid:conformance for PDF/A (2 and B
make PDF/A-2b; PDF/A-4 may have no level), pdfxid:GTS_PDFXVersion for
PDF/X, pdfuaid:part for PDF/UA, pdfe for PDF/E; older PDF/X files put
GTS_PDFXVersion only in the document information. Some write these as
attributes, others as elements, so both are read. Document properties
now has a row for them, and the notice shown when a document opens says
it, with a button to the properties: what matters there is that saving
changes in such a file, annotations included, may make it no longer
conform, and the PDF/A and PDF/X entries of File > Save a copy make one
that does. What is shown is what the file says, not what was checked.
Tests read files that claim each standard in each way, and a PDF/A and a
PDF/X made by the program's own conversion read as PDF/A-2b and PDF/X-4.

164. Settings where it was left
-------------------------------

Settings always opened at its first tab, General, so going back to a
setting of Annotations or of Rendering meant choosing the tab each time.
Now it opens at the tab seen last, in any window, but only while the
program runs: it is kept in the memory of the program, not in its
settings, so each session starts at General, as I wanted. A tab asked
for, as when a setting is chosen in Find a command, still comes first,
and it is then the one seen last. A test opens the dialog at a tab, then
again without one.

165. Sites left to Firefox
--------------------------

With *Open every PDF in py-pdftools* on, I wanted some sites to stay in
Firefox. The options page got a list of sites, one per line, kept in
the extension's own storage, which needs one more permission, *storage*,
that Firefox grants without asking. A name counts for its subdomains, and
`*` stands for any part of a name, so `*microsoft*` takes every site whose
name has "microsoft" in it, whatever its ending; a whole address pasted there
is cut down to its site. Some sites serve their files from mirrors under
other names, so the check looks at the page the PDF was opened from too,
not only at the PDF's own address. The background script reads the list
when it wakes, before it looks at the first answer, and again when the
list changes. The menu item and the button are asked for one PDF at a
time, so they still send it to py-pdftools. A test runs the matching with
node, with names that must match and names that only look alike.

166. A Flatpak
--------------

I wanted a Flatpak beside the AppImage. Flatpak puts a program on a runtime,
and the Freedesktop runtime 26.08 is the first with Python 3.14 (25.08 has
3.13), so the package needs no Python of its own: `tools/bundle-flatpak.py`
writes the manifest from the version and the wheel just made, and
flatpak-builder installs the wheel and its dependencies from PyPI into
`/app`, leaves out the parts of PySide6 the program does not use, as the
AppImage does, and makes one file, a bundle, which knows where to find its
runtime on Flathub. Flathub itself builds without the network, so this is a
bundle of my own, signed and published with the rest, not a program of
Flathub's catalogue.

Three things stopped the first builds. The icons went one folder too
high. The metadata named the old names of the desktop file and the icon,
which the Flatpak takes from its id. And AppStream's tools could not read
the icon in SVG, because a comment came before the picture: the comment
is now inside it, which is right for the RPM too. The bundle was then
installed in a separate Flatpak installation, which fetched the runtime
from Flathub, and its command line and its window were tried there.

Inside its box the program has to know where it runs: the update check
says how to install a new Flatpak, starting with the session goes
through `flatpak run`, the Firefox bridge enters the box the same way,
and the socket that keeps one instance lives in the folder the box
shares with the other instances of the same program, since each one has
a runtime folder of its own. Programs installed outside the box, such as
LaTeX, Tesseract or Ghostscript, are out of its reach; I left them so
rather than open the box to the whole system.

167. A dark theme that was not
-----------------------------

With the icon theme ePapirus-Dark, the toolbars of a dark window had
dark icons. The theme on my computer had no icons left of its own:
Papirus removed ePapirus and ePapirus-Dark in 2025, and the newer Papirus
installed over them left their folders of actions empty, with the other
folders linked to the light Papirus and an inherited theme, elementary,
that is not installed. The program offered every theme whose index names
a folder of actions. It now looks in those folders, and in those of the
themes a theme inherits (not hicolor's), and offers, uses or takes as a
dark variant only a theme where it finds at least one icon. A test makes
an empty theme and one that inherits its icons, and a dark variant that
has none.

168. Better tools to mark text
------------------------------

I wanted the tools that mark text to do more of what a reviewer does with a
pen. I read again how PDFCraft does it (its tools of comments, and the way
it turns a selection into the boxes of a mark), and began with what was
nearest at hand: the text selected. Its right click and the small toolbar
beside it now highlight it with a note in one step (the highlight is made
and selected, and the cursor waits in the box of its comment), replace it
(struck out, with the new text written at its end, as the tool Replace text
does) and insert text after it. These three work on one page only, as a mark
belongs to one page; across pages their buttons hide. The toolbar also got
the squiggly underline, which was only in the menu.

169. Letter by letter, columns and boxes
---------------------------------------

The text was selected and marked by whole words: the drag went from the word
nearest to where it began to the one nearest to where it ended. A reader who
wanted to mark a prefix, or a letter in a reading of a manuscript, could not.
PDFCraft cuts its marks at the glyphs, and I did the same, keeping the words
as the unit of everything else. The letters of a page are read when a drag
first needs them (MuPDF's raw text, with the flags of its words, about 7 ms
a page), cut into words at the spaces as MuPDF cuts them, and found again by
each word's rectangle, which is the union of its letters'; where a word
does not find its letters, or their text differs from its own, it is taken
whole, as before. The edges between letters are measured along the direction
of the writing (from the middle of the first letter to that of the last), so
turned text works too. A selection keeps, besides its two words, the edge in
each where it begins and ends; the rectangles of its first and last line are
cut there, and so is its text. The text a mark shows in the panel had the
same problem in reverse: a word counted when its middle was under the mark.
Now a word the mark covers only in part gives the letters under it, and the
letters of the page are read only for such a word.

Select text already chose a column with Alt; the tools that mark text
did not, though a column of a table is what one often wants to highlight.
PDFCraft lets its markup tools do it, and now these do too: with Alt held,
the drag marks the words the rectangle touches, one box for each line, in
one mark.

PDFCraft's Highlight has a second use: a drag that starts away from the text
draws a box, and the box becomes a highlight of that area. Here there was a
tool of its own for that (Area highlight), and the Highlight tool dragged
away from the text only snapped to the nearest words, which was rarely what
was meant. Now Highlight does both, deciding by where the drag starts
(within three points of a word, it marks text; elsewhere, it draws), and the
pointer tells which: the bar of text or a cross. The box is an area
highlight with the transparency of that tool and the colour of Highlight.

170. Marks that change their text
---------------------------------

A mark on the wrong words could only be deleted and made again, and its
comment and replies went with it. PDFCraft has an item in the menu of a
mark, Mark the selected text instead, and I took the idea in two forms. The
menu of a mark over text has Mark other text instead…: it switches to Select
text, and the next text selected, once the mouse is let go, becomes what the
mark covers; then the tool of before comes back (Escape gives it up). And
when a mark is selected and text too, the menu of the text offers to mark it
with that mark. The mark keeps everything but its boxes, in one step of the
history; it must stay on its own page, where the PDF keeps it. The strikeout
of a replacement is selected with its insert-text mark, so both count as
one; when the strikeout moves, the insert-text mark goes to its new end,
which PDFCraft leaves where it was.

The mark of Insert text went where the click was, a little above or beside
where the words meet. PDFCraft snaps it to the nearer edge of a glyph, on
the line; here it goes to the edge between letters nearest to the click
(with the letters read for the selection), at the foot of the line, on a
page not turned and in text written from left to right; away from the text,
it stays where it was clicked.

Looked at closely, the mark was still off: centred on the bottom of the
word's box, which goes down to the descenders, its tip sat inside the line
and its foot below it. A caret is drawn with its tip at the middle of the
top of its box (MuPDF draws it so, and so does the window), so that top now
goes on the baseline itself, the origin of the letters, which their reading
keeps for each word; the mark hangs below the line and points up between the
two letters. The marks of Replace text and of the menu of the text selected
go the same way, after the last letter. And an insert-text mark, like the
marks over text, no longer moves with the mouse or the arrows: it belongs to
its place in the text.

The pointer of Insert text was still the cross of the tools that draw,
though the tool now works on the text: over text it is the text cursor, as
with the tools that mark text, and the cross only away from it, where a
click still leaves the mark where it falls.

171. Defaults from use
----------------------

After months of work with the program, my own settings had drifted far from
those it starts with, and they were the better ones for daily use, so they
became the defaults (all but drawing with the graphics card, which depends
too much on the machine). The program now keeps running in the background
and File > Quit ends it too; the last session opens again; the documents
open in tabs, the tabbar shown even with one; it may use more memory (High),
draws hairlines at least a pixel wide and keeps thumbnails on disk; the
toolbars have icons of 22 points; page labels stay in their places when
pages move, without asking; and redaction boxes are white, like the paper
under them, with the hidden information removed from the redacted copy. A
setting already in a configuration file keeps its value. The tests that had
taken the old defaults for granted now set what they need, or check the new
ones.

172. Files for print
--------------------

I work with files approved for press too, and I wanted to be sure that
annotating one could not change it. I checked first what saving does. The
annotations go at the end of the file, after its last byte, and the bytes
before stay as they were; moving or turning pages writes the file again with
pikepdf, but a test file with a spot colour, CMYK, overprint, trim and bleed
boxes and a PDF/X output intent came out with all of them identical, its
page content byte for byte. The danger lies elsewhere: an annotation on the
page breaks PDF/X, and some tools rewrite the content of the pages (editing
text, objects, stamps, OCR, flattening, removing what is outside a crop), or
cut away the bleed (a crop).

So a file for print is now treated as one. It is recognised by what it says
of itself: PDF/X in its metadata, or a PDF/X output intent in its catalogue;
both are read at once. Spot colours and bleed boxes are signs too, but
weaker: of 300 PDFs of my own, mostly books and articles, 25 had one or the
other and nothing more, most of them books from publishers, and looking for
spot colours goes through every object of the file, up to half a second in a
large one. Those are looked for only if Settings asks, in another thread,
with the file opened again apart (a document of PyMuPDF is not shared
between threads). In a file for print the annotations are kept in the
separate file of stage 114, so the PDF stays byte for byte as it was;
and the two functions through which every change of the document itself
goes, transform and edit_document, take what the change does to the content
of the pages, and ask before it, once for the document. OCR asks before
reading, not after the wait. A notice says all this when the file opens,
with a button to treat it as an ordinary file.

The survey of those 300 files found a fault of its own: a PDF whose Info
dictionary MuPDF cannot read raised an error that the check of the standards
a file claims did not catch, and the notice of the opening stopped there. It
catches MuPDF's own errors now.

Its notice showed the first fault of the new text: a file in a temporary
folder that is also a file for print gets two messages in one notice, with
two buttons, and the text, squeezed beside the buttons into a narrow column,
ran past the bottom of the box. The box took its height before its text was
wrapped. Now the buttons stay beside the text only when it fits on one line
there; otherwise they go on a row under it, and the box takes the height the
wrapped text asks for at its real width.

173. Checking files for print
-----------------------------

The safeguard asks before changes; it cannot tell whether what does not ask
leaves a file whole. For that I wrote a checker, core/printcheck.py, that
compares a PDF before and after and says what differs, page by page: the
content of each page, decoded, so that other compression does not count; its
fonts, pictures, colour spaces, overprint settings, patterns and shadings,
compared object by object, without their numbers; its five boxes and its
turn; and of the document, the output intents, the XMP metadata, the Info
dictionary, the tags and the rest of the catalogue. JPEG pictures are
compared as their bytes: pikepdf does not decode them, and a JPEG encoded
again is damage. Then every page is drawn in CMYK by MuPDF and compared
pixel by pixel, and, with Ghostscript, every plate, CMYK and each spot
colour, as a press would separate them: a lost overprint, which the screen
does not show, shows there. Last, qpdf checks that the new file is not less
sound than the old.

The checker had to learn some things about its tools before I could trust
what it said, and each of them looked first like a fault of the program.
MuPDF draws a page with a highlight on it through a transparency group, even
when it is told not to draw the annotations, and the managed colours of the
whole page moved one or two levels; so the pages are drawn without their
/Annots. Ghostscript draws a page a little otherwise after other pages in
the same run (its cache of glyphs), some two hundred pixels at the edges of
letters; so each page gets a run of its own. A turned page is rasterized
anew; so the page before is given the same turn, in a copy. And MuPDF keeps
numbers as 32-bit floats, so that a whole save writes 952.1485 for 952.14844
in the widths of a font, a billionth of a point; numbers are compared to six
figures.

tests/test_printsafety.py makes a PDF/X-4 with what a press looks at (a spot
colour, an ICC colour space, a black overprinted on the spot colour, a CMYK
picture and a JPEG, an embedded font, bleed and trim boxes, an output
intent, XMP, tags) and does to it, in a window of the program, what should
leave its pages as they are, each saved as the menus save it: annotating it
apart and in the PDF, turning, moving, deleting, duplicating, reversing and
inserting pages, a bookmark; nothing may differ but the turn or the number
of pages. It also damages the file in nine ways (a JPEG encoded again, the
spot colour made CMYK, overprint off, no trim box, no output intent, no
tags, no XMP, a dot more, a font no longer embedded), each of which must be
caught, while compressing it otherwise must not; and a save that fails at
the end must leave the original as it was. tools/printcheck.py does the same
with copies of the PDFs of a folder.

I ran it on 59 of my own PDFs, chosen among some twenty-three thousand: the
19 that say they are PDF/X or have its output intent, 25 with spot colours
or bleed, and 15 ordinary ones; 17 changes each. It found five faults of the
program. Every page operation wrote the XMP metadata again: pikepdf, by
default, lays it out anew on saving, without its padding; transform now
leaves it as it is. On an encrypted file, inserting a blank page and saving
gave a file that qpdf had to repair: MuPDF writes an empty stream of a file
it keeps encrypted with the length of its encrypted data, 32 bytes, and no
data at all; before such a save every empty stream (but an attached file)
gets a space, which changes no content. A book from a publisher, PDF/X-3,
lost its whole Info dictionary when a bookmark was added: a name in it had a
space (/Spr-embedder version), MuPDF could not read it and left it out on
saving, and with it the version of PDF/X and the trapping key; such a
dictionary is now replaced, before a whole save, by the one qpdf reads,
which keeps every value. A page duplicated copied a signature field that a
preflight program had left on it, out of the form; the copy of a widget now
joins its field, and that of a field that is its own widget becomes a field
of its own, with a name of its own and no signature. And a book of 1465
pages, reversed, could not be drawn by Ghostscript past its 1021st page: qpdf
leaves the page tree flat when pages move, one node with every page, and
Ghostscript 10 stops at 1021 kids. The tree is now balanced again, in nodes
of 64, when its top node has more than 256. In the end all 59 files held.

174. A toggle for annotations apart
-----------------------------------

Whether the document open keeps its annotations apart was a checkbox in
Settings > Annotations, beside the one for new documents, and it applied
only when the settings were accepted; the two were easy to take one for the
other. It is a toggle of the window now: File > This file > Annotations in a
separate file (the File menu keeps to sixteen entries), also on a small
toolbar of the mode Annotate, with an icon of its own, a page with a note
beside it. It shows how the document keeps them, switches at once, and goes
back to how it was if the question about the annotations already in the PDF
is cancelled; with no document it cannot be used. Settings keeps only the
default for new documents.

175. A moment before a PDF opens
--------------------------------

With Open every PDF in py-pdftools, the Firefox extension sent each PDF to
the program at once, and the only way back was the button of the page that
said so. I wanted a moment to choose first, so the options page has now a
number of seconds, from 0 to 60, 0 at first. With it, the extension does not
ask the bridge yet: the tab goes to the same page, which counts down, with
Open it now, Show it in Firefox instead and Go back now (which opens it in
neither), and at the end asks the background script to open it, as the
button of the toolbar does. The menu item and that button never wait: they
are a choice already made. A test runs the parsing of the seconds in node,
as the other tests of background.js do: whole numbers, kept between 0 and
60, anything else 0.

176. Redactions applied in the document
---------------------------------------

Until now nothing under the marks was removed until a redacted copy was
written: a new file, made from the document as it was last saved, so that
the program first asked whether to save the other changes, then for a name,
and at the end the copy had to be opened to see it. Too many steps for what
is one decision. Now Redact > Apply redactions (and the item of the
right-click menu of a mark, which saved the copy before) asks one question
and removes what is under the marks from the document open, at once.

It is done as the other changes of the document itself: the annotations of
the window are written into a working copy, the engine of py-redact rewrites
it in a process of its own (which can still be stopped), and the window
goes on with the result, as one step of the history. Undo brings back the
marks and what was under them, until the document is saved. The checks
that the copy had are made on the result, against the document before: the
text still readable under a box, and the bookmarks that give it away. The
question has the box *Also remove hidden information*, which was before an
item of the menu, and it is still kept in the settings.

Metadata, Remove hidden information and Sanitize document were also copies
(the last two, of a file of their own); they change the document now, each
as a step of the history. Save redacted copy as PDF/A or PDF/X went away:
File > Save a copy does that, after the redactions are applied. Two tests
of the copy (it asked to save the other changes; it never wrote over the
document) gave place to two of the new way: the other annotations are kept,
Undo and Redo go through it, the file changes only when it is saved, and
the question can stop it.

177. Scanning taken out
-----------------------

I took scanning out of the program. File > New > New PDF from a scanner,
which drove SANE's scanimage from a dialog of its own (stage 122), went
away, with the button Scan of the start screen, the line of scanimage in
Settings > Programs and in the check of the system, and the RPM's
suggestion of SANE's packages. The pictures a scanner's own program writes
still become a PDF with File > New PDF from images, cleaned and read (OCR)
afterwards if wished. Its two modules, its test file and its twenty texts
of the interface were removed; SANE left the list of third-party software,
and so did the part of PDF4QT that was read for it.

178. The installer in Python
---------------------------

My other projects install from their source with a script in Python, and I
wanted the same here. The installer for Linux and macOS was a bash script
of nearly three hundred lines, and most of it had nothing to do with the
shell: paths, links, a menu entry, a property list for macOS. Only one part
must stay in the shell, because it runs before there is any Python: the
search for one. So `install/install.sh` is now short. It looks for a
Python 3.14 or later with venv and pip, in the same places and in the same
order as before (or takes the one given with `--python`), says how to get
one if there is none, and then runs `install/install.py` with it, passing
on every option as it came. `install.py` does the rest: the environment,
pip, the links of the two commands, the menu entry and its icons on Linux,
`py-pdftools.app` on macOS, and `--uninstall`. The Info.plist of the
application is the same text the shell wrote, kept as a template; the test
of the formats offered in Open With now reads it from there.

The new installer had to do exactly what the old one did. I ran both, one
after the other, in a home folder made for the test, with the libraries
taken from a folder of wheels instead of PyPI and with stubs for the tools
that would touch the desktop (update-desktop-database,
gtk-update-icon-cache), and compared what each left: the same files, modes
and links, the same list of files in the environment, the same output. I
did it for a first installation, an update, an installation with a file and
a foreign link already in `~/bin`, another with `XDG_DATA_HOME` set, the
uninstallation in both cases, and a Python given with `--python`. Only two
things changed: `--help` is now written by argparse, and an unknown option
is reported by `install.py`, still with its name. Since there must be a
Python to run `install.py`, `--help` and `--uninstall` also need one now.
New tests check the folders it chooses, the links, the menu entry, the
application for macOS (without `iconutil`) and what the uninstallation
leaves.

179. A page of the settings for scrolling
-----------------------------------------

I found the wheel a bit slow, and the settings that could change it were
hard to find: the speed of the wheel and of the touchpad, and the length of
the wheel's glide, were in Settings > Performance, and the overlap of Down a
screen in Documents. They now have a page of their own, Scrolling, after
Documents, in three parts: the mouse wheel, the touchpad and the keyboard.
The zoom's animation stays in Performance as Animate zooming; until then
one box animated the zoom and the wheel together, and whoever had turned it
off keeps the wheel without a glide, since the new box takes its value from
the old one while it has none of its own.

Two settings are new. The first speeds up the wheel when it turns fast:
each notch that comes less than 120 ms after the one before, in the same
direction, goes a little farther, up to twice or four times as far after
six of them; a pause, or a turn the other way, brings it back to the usual
step. It grows slowly so that a single quick notch does not jump. The
second gives the touchpad inertia. The desktop only says when the fingers
leave the touchpad (the end of the scroll); what they did just before is
the movement of the last 80 ms, kept as it comes, and from it comes their
speed. Faster than a quarter of a pixel each millisecond, the pages go on
at that speed and slow down by themselves, losing two thirds of it in about
a third of a second, as on a phone; fingers down again, a turn of the
wheel or any jump of the program stops them, and so does the end of the
document.

Then I tried it, and the speed of the wheel changed nothing. The reason was
in Qt's code for Wayland: a notch of the wheel comes with the desktop's
pixels too (about 15), besides its angle, and since a touchpad was known
by its pixels, every notch was taken for a touchpad and moved those 15
pixels, at the touchpad's speed. This was also why the wheel had felt
slow: it went an eighth of its own step, three lines of the scroll bar,
some 120 pixels. A touchpad's events, though, have a phase (begin,
update, end) or are marked as made by the system, and a notch has
neither; that is now the test. The acceleration also counts the wheel's
turn instead of its events, since a wheel of high resolution sends a
notch in several pieces, and counting them as notches sped it up even
when turned slowly.

I also found that with one page at a time the wheel did not use the speed
of the settings at all: inside the page it was left to Qt. It now goes
through the same code as the continuous view, and only past the end of the
page does it turn to the next one. The help of the settings, which never
had the speeds of the wheel and the touchpad, describes the whole page now.

180. A review of security
------------------------

Before going on, I wanted to know what a hostile document, a web page or
another user of the same computer could do through py-pdftools. I went
through the whole code by parts: the documents it opens, what it asks of
the network, the single-instance socket and the bridge with Firefox, the
extension, the programs it runs, the files it writes, and the scripts that
build and publish it. Bandit and pip-audit read the code and the locked
libraries first (the libraries had no known flaw); each lead was then
followed in the code to its end, and where it was possible, tried.

The worst was in the conversion of documents. A Markdown or LaTeX file
goes through Pandoc to LuaLaTeX, and both keep what is written for LaTeX
as it is: a line `\input{...}` or a bit of Lua put any file the user can
read inside the PDF that opens, and an HTML page could make Pandoc fetch
addresses, those of the computer itself included. LuaLaTeX did not let it
write files or run programs, but reading was enough. Telling TeX not to
read outside its folder (`openin_any=p`) changed nothing with an absolute
path, so the fix is before TeX: Pandoc reads the document in its sandbox,
which opens no other file and nothing on the network, and gives it as a
tree; the program then takes out of the tree every piece of raw LaTeX or
HTML, writes as code any formula with a command that reads or defines
others (`\input` in a formula was the way around the first fix), and keeps
only the pictures inside the document's folder, copied beside it. Only then
does LaTeX make the PDF, without network. Pictures of a .docx or an .epub
come out as before.

The bridge with Firefox made that reachable from a web page: it checked
that a file had `%PDF-` in its first bytes, but not that it was a PDF, and
a `.tex` file can start with that line. It now wants the `.pdf` name too,
and a PDF asked for from elsewhere (the bridge, the command line, another
window) is downloaded only if it is one. The page of the extension that
counts down before opening now works with a token it uses once, so that no
other page can drive it, and "Open every PDF" gives at most three PDFs a
minute from one tab.

The rest was smaller, and is all mended:

- the passwords of protected PDFs went to pdf2iso, Ghostscript and
  k2pdfopt on their command line, where any user of the computer sees
  them; they now get a decrypted copy, in a folder only mine, that is
  deleted after;
- saving a document whole made a file only I could read (0600) readable
  by everyone (0644), since MuPDF creates the file anew; the file saved now
  keeps the permissions of the one it replaces;
- without `XDG_RUNTIME_DIR` (a `su`, some ssh sessions, and always on
  Windows) the single-instance socket had a name anyone could take first,
  and so learn which documents I opened; it is now in a folder of mine,
  checked, and the program asks the socket's owner before speaking; on
  Windows the pipe's name has a secret of its own;
- attachments opened, pages copied and pictures dragged went to folders
  of fixed names in /tmp; they are now in a private folder, checked, and
  written without following links;
- rich text of a note could make Qt load a picture from the disk, or on
  Windows from another computer (which gives away the login); it now loads
  nothing; titles, authors, labels and bookmarks are shown as plain text
  everywhere, not as HTML;
- a link to a program without an extension, to a file on another computer
  or to a scheme other than the web and mail was followed after one
  question, or none; the first two are refused, the third always asked;
- a launcher of the bridge without `-P` would run a `json.py` left in
  Firefox's folder; a SyncTeX file could name a remote source for Emacs; a
  date format of a form could take hours; Skim's notes could freeze the
  window or crash it; exported CSV could carry formulas for a spreadsheet;
- among the scripts of release, the AppImage was built with a Python and
  an appimagetool downloaded unchecked, which run while the signing key is
  open: both are pinned now, by name and SHA-256; the bundles install the
  versions of `uv.lock`, by their hashes; the tokens of AMO and Zenodo go
  only to their own hosts; the check of the RPM's signature failed open for
  an RPM without one; the actions of the CI are pinned to their commits.

Every fix has its test, which failed before it.

181. Pages stored on their side
-----------------------------

A scan read by ABBYY FineReader showed a strange fault: selecting text on
it shaded every other line, and copying gave the lines out of order, while
other viewers selected it well. Its pages are stored on their side, with
`/Rotate 90`, and the text of the OCR was written into the page as stored,
so that in the coordinates of the file every line runs down the page. MuPDF
gives the words in those coordinates, and the order by columns (stage 123,
the XY cut) measured them as they came: the gaps between the lines looked to it
like the gutters between columns, and each line, or each pair, became a
column of its own. The words are now turned first into the page as it is
shown, with the page's own matrix of rotation, the order is found there,
and the words go back as they were, in that order. Upright pages do not
change. Reading by columns had the same fault, and is mended the same way.

The copy for small screens of that scan had other faults, all from the way
ABBYY writes its text. Each space is a span of its own, some 16 points
high against the 10 of the letters, so the boxes of the lines grew, and a
line with many spaces counted as a heading; the boxes and sizes are now
measured only by the letters that are seen. The picture of the scan lies
under the text on each page, and was copied in as a picture; a picture
that covers most of a page with text is now left out. A block that ran
across both columns was read line by line across them; it is now parted at
its gutter, and the columns read one after the other. The running heads
are found by the same parts, also on turned pages.

At the same time a setting came to choose the default tool, in Settings >
Documents: the tool a document opens with, the one of a mode entered, and
the one Escape goes back to after a tool that draws. Select text is the
first one now, as I mostly want to copy from what I read; Select and Hand
are the others (Select gives the Hand in Read, and Redact and Foliate keep
their own tools).

182. A smaller copy, as PDFCraft makes it, and a bar that tells the truth
------------------------------------------------------------------------

Saving a smaller copy of a scanned book, the bar stood at 7 % for half a
minute and then ran to the end at once. Two faults lay under it. The
bar only counted the pictures: the fonts, the page contents and the
writing of the file came after, said nothing, and the bar waited full.
And before the first picture, the resolution each one is shown at was
measured with PyMuPDF's `get_image_info(xrefs=True)`, which decodes every
picture only to tell which one it is: 3 s for a test book of 120 pages,
thirty for that scan. The pictures are now matched to the page's own list
of them by their size, without decoding (two of one size on a page both
take the lower of their resolutions, which can only keep more pixels).

Long work then got steps. A job announces them, with a weight each, and
passes from one to the next; the window says in which it is ("Step 4 of
6: Writing the file"), its bar counts the whole job, and a step that cannot
be measured, as MuPDF writing a file, says so, its bar moving to and fro.
After two seconds the time taken shows, and the time the step still needs
once it can be guessed, again every second so that it does not flicker.
Fixed weights were not enough: in a scan the pictures take nearly all the
time, in a file of photographs left as they are, the writing. The smaller
copy now reckons the seconds of each step before starting, from the sizes
its objects declare, never reading them: 3.5 ns for each sample of a
picture made smaller, 3.5 for a pixel of black and white coded again, 3 for
a byte written with Flate, and so on, measured on a scanned book, a scan in
one bit, uncompressed photographs and the manual. On long work the bar
keeps within 2 % of the time really gone by. The pictures count by their
pixels inside their step, so that a large scan weighs more than an icon.
Pages as pictures, text as outlines, combining files, the reading copy,
embedding fonts and the copy for small screens got their steps too.

Reading again how PDFCraft reduces a file (its crate `optimize`, read, not
copied) showed a fault of my own: a picture shown twice was measured where
it was smallest, and so drawn again too small for where it was larger; it
is now measured at its largest showing. From it came also: pictures of one
bit, and those whose pixels are only black and white, kept as CCITT G4
without loss, and drawn at 300 dpi when shown above 450, each new pixel the
sample that covers more of it, but not halftones, which that would turn
solid (more than half of the new pixels mixed, or a square of four);
tiny pictures not made JPEGs, which would blur them, and CMYK ones left
with their colours; JPEGs written by Pillow with their own Huffman tables,
after a bicubic resizing; the thumbnails of the pages, the alternate
pictures and the pictures a page lists but never draws taken out; streams
in LZW, or written out in ASCII, stored with Flate; and the PNG predictors
for pictures kept without loss, when they make them smaller. With all
that, and JPEGs no longer decoded only to see whether they were black and
white, the lossless level ran fourteen times faster on the test book.

183. Every long work with its bar
--------------------------------

After the smaller copy I looked at the other bars of the program, and
found three kinds of fault. Some jobs said nothing at all: applying
redactions, and checking them afterwards, removing hidden information,
changing the colours, looking for text only covered. They now count their
pages, and writing the file is a step of its own. The colours were changed
by one call of PyMuPDF, `doc.recolor`; its source showed that it only goes
through the pages, so I go through them myself and count. The time of
writing a file goes mostly by its objects, not by its bytes (with
`garbage=4` MuPDF compares them), more by the streams it has to compress:
`progress.writing` reckons it from the dictionaries alone, and the jobs
share it. Redaction weighs its pages by the boxes and by the pixels of the
pictures they touch, which are blanked one by one; on the manual and on a
scanned book the bar keeps within a few per cent of the time.

The second fault was older. Four dialogs worked in the window itself, with
a plain bar of their own: reading scanned pages with OCR, the searchable
copy, measuring scans before cleaning them, and downloading OCR languages.
The dialog of the long work in the background became a class, used by both:
in the window it listens to the reports while the work goes on, and gives
the work its callback, which also says when Stop was clicked. The
searchable copy has three steps; reading weighs 1.65 s a page in each
process, in as many rounds as the processes need, measured on pages of the
manual scanned at 300 dpi (a scan of my own of a book turned out to be
blank pages, which tesseract reads in no time). The download counts
kilobytes, a step for each language.

The last was in the steps on several files, whose bar moved only from one
step of a file to the next. The steps done with the library now fill their
slot as they report. That needed one change underneath: what a work reports
was kept in the module, for the whole program, and the steps run in a
thread while the window may run something else in another. Each thread now
has its own listener and its own steps (`threading.local`), and the work
run in a thread listens from that thread.

184. The extension's own version, and a quicker start
-----------------------------------------------------

Every release came with a new Firefox extension, sent to Mozilla to be
signed, even when nothing in it had changed: its version was raised with the
program's. The extension now keeps a version of its own, raised only when
its code changes. The release script packs it and has it signed only when
that version is the release's; if `firefox/` changed since the version was
last raised (git tells which commit raised it, and what changed after), it
stops before building and names the files. The notes of the other releases
say which one has the latest extension. The test of the bridge asks only
that the extension is not newer than the program.

Then I measured the start again, from launch to the first page drawn, with
the manual open. The harness now wraps the window and the canvas when the
program itself imports them, so that its own order of imports is what is
measured, and compares several versions in alternate runs, since this
computer is seldom idle. Three things went in. The bookmarks (some 20 ms
for three hundred of them) and the thumbnails now wait until the pages in
view have been asked for; if something reads the bookmarks before (going
to one, the chapter in the status bar), the tree is filled at that moment.
A document whose only annotations are links is drawn from its file, with no
copy taken out of its annotations, since links are never drawn by the
window. And the filter that notices a pen near a touch screen is set up a
moment after the start: it saw every one of the thousands of events of
building the window, some 12 ms.

Other ideas were measured and left out. Starting the drawing processes
before loading the window gained nothing, because they are now ready before
the first page is asked for, and starting them made the imports slower.
Computing the boxes of the links without PyMuPDF's objects saved 2 ms, but
MuPDF works in single precision, and one box in fifty came out a hundredth
of a point apart. pikepdf could not leave the start either: it reads the
page labels and the view the document asks to be opened in. What remains
is mostly fixed: loading Qt, PyMuPDF and pikepdf, the enumerations PySide
makes the first time each class of Qt is used, and the widgets and the
nearly two hundred actions of the window.

The waiting had a fault, which the tests on GitHub found after the release:
they run there one after the other, in one process, and stopped for an hour
at a test that had passed before. A window of an earlier test had been
closed while its thumbnails waited, and the call came later, on a timer of
the window that no longer existed; the error opened the program's dialog,
which nobody was there to close. The work that waits is now handed to Qt
with the view as its context, so that it goes with the window, and so is the
other work left for a moment later (packing the toolbars after a drag, among
others), which had the same fault without showing it. 1.57.1 has the fix,
with a test that closes a window at that moment.

185. Three slow places, measured
-------------------------------

I measured the program again, now with my own configuration file and a test
document of 300 pages with 5,158 annotations, and found three slow places.

The first was the scrolling of that document: each step took 26 ms, too much
for sixty pictures a second, where the manual took 2. The cause was the small
balloon beside an annotation whose comment is not seen on the page, of which
the document has nearly three thousand. To keep its size on the screen at any
zoom, it was an item that ignores the view's transformations. Qt keeps such
items out of its index of what lies where, and tries every one of them at each
repaint, asking each time the bounds of the annotation it belongs to: a repaint
went through all the annotations of the document, not only those in view. I
saw it in a scene of Qt alone, with nothing of the program: the balloons took
one repaint from 71 measurements to some 5,100. The balloon now undoes the
zoom, and the scale and the turn of its page, by a transformation of its own,
given again when the zoom changes; and the icons of notes and the balloons are
fitted to the zoom only on the pages near the view, the others when the view
comes to them. A step of the scroll takes now 2.5 ms, a jump to a page 3.3 and
a step of the zoom 4 (it took 35).

The second was the configuration file. Every setting asked for read and parsed
the whole file, some fifty times while the window was built; mine has 42 KB,
most of it what the window keeps of itself, and a parse takes 1.7 ms. The
measurements of the start had used an empty configuration, so they never saw
it. The file is now parsed once and kept, and read again only when its time,
size or inode change; the first page came 80 ms sooner, at 480 ms.

The third was opening the annotated document: its first page waited 1.2 s,
while all its annotations were read (about a tenth of a millisecond each,
spread over some twenty-six calls of PyMuPDF, so that the reading itself could
not be made much faster). Now the annotations of the pages the document opens
at are read first, and those of the first pages for as long as 80 ms allow,
so that a document with few is read whole, as before; the rest is read from a
copy of its own, 15 ms at a time between the events of the window, while the
first page is drawn. It came at 0.63 s, and every annotation was read at 1.1 s.
The danger was a list read only in part: a save made then would have written
the document without the annotations not yet read. So the window's lists of
annotations are properties now, and whatever asks for them before the end (a
change, saving, the Annotations panel, another tab) has the rest read at once
and gets them whole. The whole list keeps the places of the part given before,
so that an annotation chosen in the meantime is still the same one. A document
whose annotations are in a file apart, or with a copy to recover, is read whole
at once, as before. The reading aloud already had a method of the same name as
one of mine, which hid it without a word: the test that waited for the rest
never ended, and the names were changed.

186. Opening as quickly as Okular
--------------------------------

Okular showed a document almost at once, and py-pdftools did not. Most
documents come to py-pdftools from the file manager while it runs in the
background, so I measured that path: from the start of `py-pdftools-gui
book.pdf` to the first page drawn, it took 330 ms, and the opening itself
was not the slow part. The start that hands the file to the program running
took 130 ms. Python itself starts in 9 ms, but the start imported the module
of moving through a document, with PyMuPDF and Qt, only to split
`book.pdf#page=3` into a file and a place, and reached the program through
Qt's local socket. The two small functions it needs (that one, and the one
that tells an address of the web) went to a module of the standard library
alone, `core/places.py`, and the start speaks now through a Unix socket of
the standard library, to the same server, after the same check that the
program answering is the user's own; Windows, where it is a named pipe,
keeps Qt's. It takes 26 ms. The other 100 ms were a window built for the
document: the program keeps one ready for the next document, but with tabs
on, as they are at first, the new tab was always a new window. The tab now
takes the window kept ready. The first page of the manual is drawn now some
115 ms after the start, where it took 330.

The tests found a fault of the stage before, now and then: the message of
the opening was written before the later reading of the annotations began,
and counted those read so far as all of them. It counts them only when all
are read.

187. One page a row, by name
----------------------------

The menu View > Page layout had the views of two, three, four and six pages
side by side, each with its key (Ctrl+Shift+2, 3, 4 and 6), but not the
plainest one, a page to each row: it was only what remained when none of
the others was ticked, and the way back to it was to press the same key a
second time, or to untick the view in use. Then came Single-page view, with
Ctrl+Shift+1, the key the others had left free. It belongs to the same group
of the menu and is ticked whenever none of them is, so that the menu always
shows the layout in use; unticked by hand while it is alone, it stays
ticked, since there must always be one. Ticking it unticks the view side by
side, and that already lays the pages out again, so it does not lay them out
a second time.

188. States that show themselves
--------------------------------

That small change made me look at the whole interface again, from its
source, for the same kind of fault: a state that is in effect but is shown
nowhere, a choice whose current value cannot be seen, a command reachable
in one way only. The list had eight faults and twenty-six ideas, and I made
almost all of them, each as a change of its own.

The faults came first. Ctrl+A and Ctrl+G did nothing until the Edit menu had
been opened once, because their actions were enabled only when it opened.
The copies in grey, in reading colours or in another PDF version were made
from the file as last saved, without asking to save the changes first. Some
boxes and the thumbnails were measured in pixels, and on my laptop, at twice
the scale, the text did not fit and the thumbnails were blurred.

Then the states. The turn of the view, the fits, the page by page view and
the brightness are now ticked entries of their groups, each with a named
way back (Upright, Normal brightness and contrast, Usual layout), as Single-
page view was. The status bar says what hides part of the document (no
pictures, annotations hidden, the view turned), and a click on the word
undoes it. Settings sets in bold what differs from the defaults, by
comparing every widget with a hidden copy of the dialog made with an empty
configuration, the same copy that Reset this page uses. Status messages,
which go away after eight seconds, are kept, the last thirty, under Help >
Recent messages. A document that opens where it was left says so, and its
start goes into the history of the jumps.

Two ideas were larger. In the split view, the two sides can scroll
together, page by page, keeping the distance between them: a translation
beside its original. And a document can be shown twice, in a second view on
the other side, to read the notes at the end beside the text. The second
view is not a second document: it shows its own copy of the first one's
file, but its annotations are those of the first, and what is annotated,
undone or saved there is done in the first, which shows it back. Changes
of the pages are made only in the first. The second view is never watched
for changes on disk, keeps no recovery copy, does not enter the session,
and closes with the first. Opening the file and then the copy at once left
its first page white, so it opens only the copy.

Along the way the tray icon got a fuller menu (Open, the recent documents in
a submenu, Settings, the manual, What's new, About), printing a Pages field
that takes ranges and a preview, File > Open recent the folder of names
repeated and the missing files greyed, and the tabs Ctrl+Tab and a list of
the documents open. One fault of the list, about the tool chosen after an
annotation, I left for later.

189. The word index, again from pdf-word-finder
-----------------------------------------------

The word index came from pdf-word-finder at stage 26, and since then that
program went on by itself. Its version 1.7 got a new window, and most of
what it learnt there was worth having here too, although the window itself,
in tkinter, was not: only its ideas came, written again for the Qt dialog.

One thing was a plain fault, and ours had it as well. "In alphabetical
order" ordered the list but not the detailed report, which kept the order
in which the terms were written; `find-words --sort` did the same. Now both
reports follow it.

The rest changes how the dialog is used. Before, every option waited for
another click on Find. Now the options of the report (the page in the file,
the order, detailed, the context) only draw the last result again, and
those of the search start a new search by themselves, a quarter of a second
after the last change, on the text already read; the fragments of context
are always made, so that showing them costs nothing. For this the report
became a list of lines that know what they are (a term, a page, a
fragment, a term not found), and the dialog uses that to put the terms in
bold and to highlight each place in the fragments, in the colours of the
selection, which serve a dark theme as well as a light one. When it opens,
a line says how the document is numbered ("245 pages, numbered i–xii,
1–233"), so that one knows at once which labels the index will give. The
first search reads the text of every page, and on a long book the dialog
used to freeze under a busy cursor; the document belongs to the main
thread, so the reading stays there, but a page at a time, with a bar that
counts them and a Cancel button (or Esc, which closes the dialog only when
nothing is being read). There are keys for searching, reading a list,
saving and the help on how to write the terms, and the options are kept
for the next time.

Keeping them showed a small trap. The dialog called its spin box of
characters `width`, which hid the window's own `width()`; the code that
keeps the options asks for the dialog's size, and it failed in silence.
The box is now `context_width`.

Before the release, the suite in a Fedora 45 container failed a test of
Skim's notes that times the reading of 200,000 escapes of RTF: 0.06 s
alone, 0.89 s with all the tests running at once, against a limit of
half a second. The limit is now five seconds, which a reading in linear
time never reaches and a quadratic one would pass by minutes.

190. Open recent, filled when it opens
--------------------------------------

Since 1.61.0, File > Open recent greys a document that is no longer where
it was, and for that it asks the disk about each one. It did so whenever
the list changed, and the list changes with every PDF opened, which goes
to the top. On a local disk the four questions of a short list take less
than half a millisecond, and the start of 1.62.0, measured against that
of 1.60.0, before all these changes, was no slower. But a recent file on a
network share that is away, or on a disk that sleeps, can make one such
question wait for seconds, and the PDF just opened would wait with it. The
menu is now filled when it opens, as the tray's was already: a slow disk
can only delay the menu, never the opening of a document. The start
screen still asks when it is shown, since it has to show the covers.

191. Word documents, and half the time
-------------------------------------

A document opened as a PDF went through Pandoc and LaTeX, and LaTeX ran
twice, always: the second run is what fills cross-references, a contents
list or citations. Most letters and short papers have none of these, so
now it runs once when the LaTeX has nothing a second run would fill; a
nine-page `.docx` took 4.8 seconds instead of 10.7, with the same bookmarks
and links. The old Word format (`.doc`, Word 97-2003) could not be read by
Pandoc at all. LibreOffice, from the system or from Flathub, now makes each
one a `.docx` first, with a profile of its own and in a folder of the cache
that the Flatpak can also see, and Pandoc goes on from there. Several
documents chosen at once in the file manager used to open only the first;
the menu entry now passes all of them, and the program in the background
converts them one after another.

192. Flattening that keeps the look, and a faster palette
--------------------------------------------------------

Flattening drew each annotation anew with MuPDF. For an annotation made by
another program this was a loss: a stamp with a picture came out faded, a
stroke drawn by hand was smoothed, and what that program had drawn was
gone. An annotation not changed since the document was opened is now
flattened with the drawing the file already has, and one hidden in the PDF
stays hidden. Find a command, the palette of commands, waited half a second
or more the first time after a new version, while it made the list of
settings it can also find; it shows at once now, and makes that list just
after. With the box empty, the command chosen last is on the top row, so
that Enter runs it again.

193. The AppImage on a new Ubuntu
---------------------------------

The AppImage of 1.63.0 did not open on a new Ubuntu 22.04: Qt, since 6.5,
needs `libxcb-cursor` and seven other small X11 libraries for its window,
and many systems do not install them. Fedora has them all, so I never saw
it; a container like the test of the catalogue of AppImages showed it at
once ("no Qt platform plugin could be initialized"). The AppImage now
carries them, from Debian 10, pinned by their SHA-256 and with their
copyright notices, and the `sitecustomize.py` of its Python loads each one
only when the system lacks it, before Qt starts. `libxkbcommon` and its x11
library come together or not at all, since they work only in the same
version. The `.deb`, which is made from the AppImage, uses them the same
way.

194. Why Okular opened faster
----------------------------

Okular showed a document almost at once, and py-pdftools did not. This
time I measured on the real Wayland screen instead of offscreen, with the
timestamps of `WAYLAND_DEBUG`, and the first thing found had nothing to do
with the program: the computer had been in the power-saving profile since
its last start, with the processor held at 2.1 GHz and no turbo, so every
program was some two and a half times slower than in the measurements of
stage 186. The same throttled processor still showed the difference,
though: Okular's window came in 530 ms, ours in 2.1 s from a cold start.
Most of a cold start is Python loading Qt, PyMuPDF and pikepdf, which is
why the program waits in the background; so I looked at that path.

The most visible fault was not slowness. When the file manager starts the
program, the desktop gives that start a permission to bring its window to
the front (`XDG_ACTIVATION_TOKEN`), and the start, which only hands the
file to the program running, threw it away. KWin then could leave the
window behind the others, and the icon of the start bounced until its time
ran out, so that a document already shown seemed still to be loading. The
start now sends the permission with the files, and the program puts it
where Qt's plugin of Wayland reads it while the window comes up; one not
used in three seconds is taken away.

The rest was work done before the first page that could be done after it,
or not at all. A document was opened twice, once only to try its password;
the annotations of the far pages were read for up to 80 ms before the first
page (all the 801 links of the manual); `config.toml`, which every opening
writes, was parsed again, 59 KB of it; PyMuPDF read the whole outline at
every opening, also in the processes that draw the pages and never use it;
and pikepdf opened the file a third time to learn that a document had no
page labels. Each of these went. The largest single cost was elsewhere:
two filters of events of the whole application, one for the mouse's side
buttons and one for the pen near the screen, saw every event of every
object (some 10,000 while a window is built), each through Python. The
side buttons are now caught on the window of each document, and the pen
by the program's own application, which Qt tells alone. On the slow
processor the first page of a document opened from the tray came in 632 ms
instead of 1.3 s, and the window kept ready for the next document took 550
ms to make instead of 900; it is also made only when the mouse and the
keyboard have been still for a second, since making it stopped the pages
being scrolled.

195. What the release of 1.65.0 found
-------------------------------------

The release of 1.65.0 stopped twice before it was published, both times on
Copr, which builds the RPM again on each Fedora and runs the tests there.
On Fedora 45 one test of the annotations read late failed: it looked at the
copy of the file that the reading opens, but Copr's processors read all the
annotations of its document in the first step of 15 ms, and the copy was
already closed. The test now reads nothing in its step, on any machine. On
Rawhide nothing was built at all, since Fedora had moved to uv-build 0.14
and `pyproject.toml` asked for less than 0.14. I built the wheel and the
source package with 0.14 and compared them with those of 0.13 (the files,
the metadata, the entry points, the contents byte by byte); they were the
same, and the range now goes to 0.15. Five of my other projects had the
same range, and got the same change.

The tests of GitHub had failed every week since 21 December, on six tests
of the annotations that passed here. The installer the CI uses takes the
newest PyMuPDF, 2.3, while `uv.lock` keeps 2.1, so I made a copy of the
environment with 2.3 and the six failed in it too. The file was the same in
both versions; what changed was the rectangle PyMuPDF gives of an
annotation, which since 2.3 leaves out the margins of its `/RD`. The program
takes the border off that rectangle, or `/RD`, to find the box itself, so
with 2.3 it took it off twice: a rectangle with a border of 4 points lost 2
on each side at every save, and the annotations that seemed moved were
written again at the end of the page, out of their order and out of their
layers. The rectangle is now read from the `/Rect` of the file
(`pdfdoc.annot_rect`), turned to the page as PyMuPDF did, and redaction uses
it too; with it the whole suite passes with 2.1 and with 2.3.

The last thing was a run of the whole suite in one process, as the
Windows job does it, which printed its results and did not end. The tests
of `annotate/` and `pages/` alone left 11,636 windows and other top-level
widgets open, and Qt took 85 s to delete them at exit; with the whole suite
it went on for more than half an hour. Each test file now deletes the
windows it leaves when it ends. That brought out a fault of the program
itself: the window of imposition asked for its panels to be sized at the
next turn of the event loop, with a timer that Qt did not tie to the
window, and a window deleted before then gave the error dialog. Fourteen
timers of the kind were tied to the object they act on. The dialog also
showed why the run had stood still: in a test it waited for a click that
no one gave, so an error nothing caught now fails the test, with its
traceback. The whole suite runs in one process in 13 minutes, and ends
with pytest.

196. A file still being written
-------------------------------

A day after 1.65.1, the window failed while it reloaded a PDF that LaTeX
was writing again: `ValueError: max() iterable argument is empty`, from
the layout of the pages. MuPDF opens the beginning of a PDF without an
error; it repairs it, finds no page in it yet, and gives a document of none,
and the layout had never met one. The watcher only tells the window that
the file changed, not that it is whole, so the cure is in the opening: a
document without pages is now refused, with a line in the status bar, and
the one shown stays as it was. When LaTeX ends, the file changes once
more, and the watcher opens it then, at the same page. The test writes the
first lines of a PDF over the document open, as a program in the middle of
writing leaves them, and failed with the same error before the change.

197. No more Flatpak in the releases
------------------------------------

With 1.65.3 the Flatpak left the releases, as in my other programs. It
made every release longer, and it is the form of the program that can do
least: from its box it reaches none of the programs installed outside it.
`tools/release.py` makes it now only with `--flatpak`, and the READMEs and
the manuals tell how to make it from the source with
`tools/bundle-flatpak.py`; 1.65.2 has the last one. One thing in the
program had to follow: Help > Check for updates told a Flatpak copy to
download the new `.flatpak` from the page of the release, a file that is
no longer there. It now says to download the source of the new version,
make the Flatpak in its folder and install that. A new test checks that a
release chooses no Flatpak unless it is asked for one.

Testing
-------

The program has 1,620 tests (`uv run python tools/test.py` runs them at
once, each file in a process of its own, in some thirty seconds;
`uv run pytest`, one after the other): those of the four programs, moved
into the new package (96 of annotations, 71 of redaction, 115 of pages,
labels and layers, 87 of imposition), and those of what is new: the command
line as a whole and its completion in bash and fish, the modes of the
window, the boxes as redaction marks, the working copies with their undo and
redo, the page labels written by PyMuPDF as pikepdf writes them, the moving
through a document (bookmarks, links, the history, the views, tabs,
reloading), the security of documents (text only covered, hidden layers,
passwords), the toolbars, combining files and PDFs of pictures, smaller
copies, pages made pictures, links, forms and signatures, the menus and
toolbars, the exports, splitting, the PDF version and linearized copies,
copies in grey and with text as outlines, damaged files, the layers panel,
the new ways of moving and finding, pictures of areas, the toolbar of the
selection, the start in the background and the settings, the toolbar of the
pages, the tooltips, quick find, the check of the configuration, the
properties of a PDF, the word index, what the start leaves for later, what
the window keeps of itself in the file of configuration, the annotations
kept in a separate file (every field there and back, with the PDF changed by
another program, a page turned since, the switch both ways, and the exact
copies of what is taken out of the PDF), Skim's notes in both their forms
and back again, the documents made by Pandoc, the engines that draw the
pages (each one against MuPDF, on turned and cropped pages and in tiles,
also with Fedora's Qt PDF), the start with the session on Windows (in a
registry made in the test) and the events of macOS, the signing of a release
(with a key made in the test), the check for a new version (against an
answer made in the test: the tests never go to the network), tables, the
user's words and the cleaning of OCR, snapshots, spelling, SyncTeX (with
pdflatex where it is installed), black and white scans, the object
inspector, photographs flattened, the accessibility check, asking a language
model (against a server made in the test), the objects of the page moved,
resized, deleted and recoloured, scanned pages cleaned, the caret, the one
to six pages across, the outlines of links and pictures, formulas (with
LaTeX where it is installed), the order of the text by columns, Revert, the
formats offered to the file managers, the fingerprints computed by the
drawing processes, a page given up for when its process does not answer, the
fast reading of annotations on turned pages, the cells of a comparison
grouped, the panel closed and opened again, the text of OCR in every script
and on turned pages, the bookmarks as text and back, OCR read again (with
tesseract where it is installed), the user's own comments, the contents page
(with and without labels), objects moved with the clips of their own and
freed from those they share, text written again in its own font (every block
of a page, unchanged, the same to the pixel; a letter its subset lacks; the
margins), the bookmark named in its panel, the split before the pages
chosen, the menu Edit > Pages, several bookmarks at once, the thumbnails
evenly spaced, the touchpad and the speeds of scrolling, the profiles of
keys, documents opened in Read, the one arrow, the nine new themes, the
names an icon theme lacks remembered, the processes that draw made ready
before the first page, the recent documents left out at first, documents
converted without reading other files or the network, the bridge and the
downloads taking only PDFs, passwords kept off command lines, the
permissions of files saved, the private folders and the socket's owner, rich
text that loads nothing, document strings shown as plain text, links to
other computers and schemes, the extension's tokens (with node, where it is
installed), the downloads of the release pinned by their hashes, the order
of turned pages and their copy for small screens, the default tool, the
steps of long work and their time, the version of the Firefox extension and
the files changed since it was raised, the smaller copy as PDFCraft makes it
(black and white without loss, every picture measured without decoding it,
the weight of each step), the configuration parsed once, the balloons of
comments of the same size at any zoom, the annotations read in two times
(and whole when asked for before), a document handed to the program running
without loading Qt nor PyMuPDF, with its permission to come to the front,
and in the window kept ready, the states shown in the menus and the status
bar, the settings that differ from the defaults, the two sides of the split
view scrolled together, the second view of a document, the word index
redrawn, searched again and stopped while it reads, the file opened once,
the configuration kept as written, the outline read when asked for, the side
buttons caught on each window, the rectangles of annotations kept through
saves whatever PyMuPDF gives, a file reloaded while it is still being
written, the Flatpak made only when asked for, the Spanish interface (every
text translated, and none left over) and the packaging. The windows of the
four modes are tested as a user would use them, with mouse events on the
pages; the redactions are also applied in a process of its own, as the
window does it, and imposition runs its commands in one. The window was
checked by eye as well, with screenshots of each mode in both languages, and
the user manual was compared, sentence by sentence, with the menus, the keys
and the dialogs of the program. The RPM runs all the tests again with
Fedora's packages (without pyHanko, so the tests of the signatures are
skipped there). The Linux installer was run in a home folder made for the
test, and compared there with the one in bash it replaced (stage 178). The
program has 294 files of Python, around 83,400 lines (some 15 % of them
comments and docstrings), and 5,012 texts of the interface in Spanish.
