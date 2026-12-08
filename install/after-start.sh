#!/bin/sh
# Run by the image's entrypoint once the product is up (compose: command ["--after", "..."]). Safe to run again.
# LAYER 2, compiled and run on a GitHub runner (FIRST-RUN-UNKNOWNS.md U5, U6, U7).
iris session IRIS -U SC < /home/irisowner/app/install/install.script > /data/install.log 2>&1
echo "after-start finished, see /data/install.log"
