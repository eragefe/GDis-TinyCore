GDis Tiny Core Repository

Custom Tiny Core Linux extensions for the GDis Crossover audio system.

Platform

Distribution: piCore / Tiny Core Linux 17.x

Architecture: aarch64

Target hardware: Radxa ROCK Pi S

Repository

Extensions are stored in:

repository/17.x/aarch64/tcz/

Each extension includes its dependency file (when required) and checksum file.

Repository URL:

https://eragefe.github.io/GDis-TinyCore/repository/

Browse available extensions:

https://eragefe.github.io/GDis-TinyCore/repository/17.x/aarch64/tcz/

Installing GDis Crossover

1. Save the current Tiny Core mirror

Open a terminal on your Tiny Core system:

sudo cp /opt/tcemirror /tmp/tcemirror.original

2. Configure the GDis repository

Set the custom repository as the temporary extension mirror:

echo "https://eragefe.github.io/GDis-TinyCore/repository/" | sudo tee /opt/tcemirror

Tiny Core automatically appends the appropriate version, architecture and tcz directory.

For example:

https://eragefe.github.io/GDis-TinyCore/repository/17.x/aarch64/tcz/

3. Install GDis Crossover

tce-load -wi gdis-crossover

This downloads and installs GDis Crossover and its declared dependencies, and adds the extension to the OnBoot list.

4. Restore the official Tiny Core repository

After installation, restore the original mirror:

sudo cp /tmp/tcemirror.original /opt/tcemirror

This ensures future extension installations continue using the official Tiny Core repository.

5. Save Tiny Core configuration

Back up the system configuration:

sudo filetool.sh -b

Available Extensions

See the extension directory for the complete package list.
