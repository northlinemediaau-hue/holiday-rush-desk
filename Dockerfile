# LAYER 2, NOT BUILT YET. See FIRST-RUN-UNKNOWNS.md.
# The organiser's required image, plus our code. Nothing is installed from the internet at build time.
FROM containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3

USER root
# /data is shared with the setup container (CSV files, load report, settings). Owned by the product's user.
# chmod 777 /data: whichever container makes the volume first, the install log can be written.
RUN mkdir -p /data /home/irisowner/app && chown -R irisowner:irisowner /data /home/irisowner/app && chmod 777 /data
USER irisowner

COPY --chown=irisowner:irisowner module.xml /home/irisowner/app/module.xml
COPY --chown=irisowner:irisowner src /home/irisowner/app/src
COPY --chown=irisowner:irisowner core /home/irisowner/app/core
COPY --chown=irisowner:irisowner bridge /home/irisowner/app/bridge
COPY --chown=irisowner:irisowner config /home/irisowner/app/config
COPY --chown=irisowner:irisowner data /home/irisowner/app/data
COPY --chown=irisowner:irisowner install /home/irisowner/app/install
# Windows checkouts do not keep the execute bit, and the entrypoint may run this file directly.
RUN chmod 755 /home/irisowner/app/install/after-start.sh
COPY --chown=irisowner:irisowner ui /home/irisowner/app/ui

# Embedded Python finds our packages (the image already sets PYTHONPATH to the product's own folder). U11.
ENV PYTHONPATH=/usr/irissys/mgr/python:/home/irisowner/app
# Today, for the dataset snapshot. Contest rules allow 2026-12-11. Override with RUSH_AS_OF in .env.
ENV RUSH_AS_OF=2026-12-11
