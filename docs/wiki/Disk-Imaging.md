# Disk imaging

The DISK tab handles the hard drives, CF cards and SD cards some games boot from, on a USB IDE/SATA
dock or a card reader. Images go to an external drive, the image store.

## Reading

- **READ** copies the whole drive into the store, hashes it, and marks the all-zero blocks as holes,
  so a mostly empty drive takes less space. The bytes and the hashes never change.
- **IMPORT** files an image you copied into the store's `_incoming` folder from a laptop.
- **DRIVE INFO** shows what the drive says about itself.
- **MAME CHECK** compares an image against MAME's reference CHDs in the store's `_chd` folder.

## Writing

**WRITE** puts an image onto another drive. **RESTORE** puts an image back on the drive it came from.
**FORMAT** makes a quick FAT32, exFAT or ext4 filesystem. All three:

1. start with a check of the target drive,
2. are armed by a hold on the 7-inch screen,
3. and, for WRITE and RESTORE, end with two read-backs that have to match the image.

## Looking inside an image

**FILES** opens a stored image on the 7-inch screen without mounting it: its folders, photos, PDF
pages and text, a search by name and inside documents, possible duplicates, and deleted files (marked
as such, since what comes back can be incomplete). **COPY TO THE STORE** copies a file or folder out
into the store's `_exports` folder, with a SHA-1 for every file. Nothing is ever written to the image.

## Things to know

- The dock's bridge resets when a drive is asked for SMART data, so GATBOX never asks.
- A CF-to-IDE adapter on the dock wants its +5 V from the dock's own Molex and nothing else. With a
  separate supply beside the dock's, only 1 of 6 power-ups came back right.
- A weekly sweep re-hashes every stored image and says if one has changed.
