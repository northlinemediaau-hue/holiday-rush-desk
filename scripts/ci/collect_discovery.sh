#!/bin/sh
# Writes one plain-text file per first-run question into the folder given as $1. Never stops on a failure:
# the point is to record what the real product does. Each file name says which FIRST-RUN-UNKNOWNS item it answers.
out="${1:-discovery}"
mkdir -p "$out"
B=http://localhost:52773
AUTH="-u SuperUser:SYS"
note() { echo "$1" >> "$out/00-index.txt"; }

note "U5  01-readiness.txt   how long until the product answered, and what the first answers were"
{ date -u; docker compose ps; } > "$out/01-readiness.txt" 2>&1
sh scripts/ci/wait_ready.sh 120 >> "$out/01-readiness.txt" 2>&1      # setup has finished or given up, so a short wait is enough

note "U5  02-backend-version.txt   does GET /api/SC/scdata/v1/backend-version exist"
curl -s -i $AUTH $B/api/SC/scdata/v1/backend-version > "$out/02-backend-version.txt" 2>&1

note "U1 U2  03-sql-tables-and-columns.txt   every SC_Data table with its columns, and our mapping checked against them"
curl -s -X GET $AUTH "$B/rush/api/admin/discover" > "$out/03-sql-tables-and-columns.txt" 2>&1

note "U1  04-model-objects.txt   the product's own model view of the objects we use"
for o in PurchaseOrder SupplyShipment SupplyShipmentLine ProductInventory Issue Location; do
  echo "=== $o" >> "$out/04-model-objects.txt"
  curl -s -i $AUTH "$B/api/SC/scmodel/v1/objects/$o" >> "$out/04-model-objects.txt" 2>&1
  echo >> "$out/04-model-objects.txt"
done

note "U3  05-load-report.txt   what the loader inserted, skipped and rejected"
docker compose exec -T sco cat /data/load-report.json > "$out/05-load-report.txt" 2>&1

note "U9 U10  06-issues.txt   the issues the ingest raised, as the product's own API lists them"
curl -s -i $AUTH "$B/api/SC/scdata/v1/issues?pageSize=50" > "$out/06-issues.txt" 2>&1
curl -s $AUTH -X POST "$B/rush/api/admin/ingest" > "$out/06b-second-ingest-should-create-none.txt" 2>&1

note "U6 U7  07-webapp.txt   is the web application there, and does the page and an endpoint answer"
{ curl -s -i "$B/rush/" | head -20; echo; curl -s -i "$B/rush/api/meta" | head -30; echo; curl -s -i "$B/rush/api/lots/next?item=PART004&asOf=2026-12-11"; } > "$out/07-webapp.txt" 2>&1

note "U8  08-cube-and-kpi.txt   KPI definitions and values, cube build"
{ curl -s -i $AUTH "$B/api/SC/scbi/v1/kpi/definitions"; echo;
  curl -s -i $AUTH "$B/api/SC/scbi/v1/kpi/values/RushSupplierOnTimeCommitted"; echo;
  curl -s -i $AUTH "$B/api/SC/scbi/v1/kpi/values/RushSupplierOnTimeCommitted?expandDimension=supplier"; echo;
  curl -s -i $AUTH "$B/api/SC/scbi/v1/kpi/values/RushSupplierOnTimeRequested"; } > "$out/08-cube-and-kpi.txt" 2>&1
docker compose logs setup > "$out/08b-setup-log.txt" 2>&1

note "U5 U6 U17  09-install-log.txt   output of the one-time install: compile result, the web application as the product stored it, the task and its next run"
docker compose exec -T sco cat /data/install.log > "$out/09-install-log.txt" 2>&1

note "U11  10-environment.txt   product version, the container's own python3, PYTHONPATH, user"
docker compose exec -T sco sh -c 'env | sort; id; iris list; python3 --version; ls /usr/irissys/mgr/python | head' > "$out/10-environment.txt" 2>&1

note "U13  11-open-meteo-from-runner.txt   does the weather service answer from the runner (not the container: see 11b)"
curl -s -i "https://api.open-meteo.com/v1/forecast?latitude=40.26&longitude=-76.80&hourly=relative_humidity_2m&timezone=GMT&forecast_days=1" | head -30 > "$out/11-open-meteo-from-runner.txt" 2>&1

note "U15 12-resources.txt   memory, disk, image size, cpu"
{ docker stats --no-stream; df -h /; docker images; nproc; free -m; } > "$out/12-resources.txt" 2>&1

note "--   13-ipm.txt   is IPM (zpm) present in the image (not a U item)"
docker compose exec -T sco sh -c 'echo "zpm \"version\"" | iris session IRIS -U SC' > "$out/13-ipm.txt" 2>&1

note "U11 U12  14-embedded-python.txt   the Python inside IRIS (version, sys.path), does it import our package, /api/meta and /api/lots/next through it"
docker compose exec -T sco iris session IRIS -U SC < install/discover-python.script > "$out/14-embedded-python.txt" 2>&1
note "--   15-sco-log.txt   console log of the product container (did --after run, and when)"
docker compose logs sco > "$out/15-sco-log.txt" 2>&1

note "U5  16-image-config.txt   the organiser image's Entrypoint, Cmd and Healthcheck (what our command line replaces)"
docker image inspect containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3 --format '{{json .Config.Entrypoint}} {{json .Config.Cmd}} {{json .Config.Healthcheck}}' > "$out/16-image-config.txt" 2>&1

note "U1 U2 U4  17-sql-columns-direct.txt   SC_Data columns straight from the product's SQL (works even if our web application is down)"
docker compose exec -T sco iris session IRIS -U SC < install/discover-sql.script > "$out/17-sql-columns-direct.txt" 2>&1

note "U4  18-webgateway-log.txt   web gateway container log (needed when port 52773 stays dead)"
docker compose logs webgateway > "$out/18-webgateway-log.txt" 2>&1

note "U13  11b-open-meteo-from-container.txt   does the weather service answer from INSIDE the product container"
docker compose exec -T sco python3 -c "import urllib.request;print(urllib.request.urlopen('https://api.open-meteo.com/v1/forecast?latitude=40.26&longitude=-76.8&hourly=relative_humidity_2m',timeout=10).status)" > "$out/11b-open-meteo-from-container.txt" 2>&1
note "U18  19-ipm-load.txt   does the Package Manager load our module.xml (last step, may change the web application; never fails the run)"
docker compose exec -T sco sh -c 'echo "zpm \"load /home/irisowner/app -v\"" | iris session IRIS -U SC' > "$out/19-ipm-load.txt" 2>&1 || true
echo done
