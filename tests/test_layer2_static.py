"""Static checks on the product-side files (nothing here runs the product)."""
import os
import re
import unittest

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# SQL reserved words, written down from memory of the IRIS list. Only HOUR, GET, GLOBAL, GO, GOTO, GRANT, GROUP and
# HAVING were read from the InterSystems page (by the second reviewer, 9 Dec 2026); the rest is not verified.
RESERVED = set("""ABSOLUTE ADD ALL ALLOCATE ALTER AND ANY ARE AS ASC ASSERTION AT AUTHORIZATION AVG BEGIN BETWEEN BIT BOTH BY
CASCADE CASE CAST CHAR CHARACTER CHECK CLOSE COALESCE COLLATE COMMIT CONNECT CONNECTION CONSTRAINT CONTINUE CONVERT COUNT
CREATE CROSS CURRENT CURSOR DATE DAY DEALLOCATE DEC DECIMAL DECLARE DEFAULT DEFERRABLE DELETE DESC DESCRIBE DISCONNECT
DISTINCT DOMAIN DOUBLE DROP ELSE END ESCAPE EXCEPT EXEC EXECUTE EXISTS EXTERNAL EXTRACT FALSE FETCH FIRST FLOAT FOR FOREIGN
FOUND FROM FULL GET GLOBAL GO GOTO GRANT GROUP HAVING HOUR IDENTITY IMMEDIATE IN INDICATOR INITIALLY INNER INPUT INSERT INT
INTEGER INTERSECT INTERVAL INTO IS ISOLATION JOIN LANGUAGE LAST LEADING LEFT LEVEL LIKE LOCAL LOWER MATCH MAX MIN MINUTE
MODULE MONTH NAMES NATIONAL NATURAL NEXT NO NOT NULL NUMERIC OF ON ONLY OPEN OPTION OR ORDER OUTER OUTPUT OVERLAPS PAD
PARTIAL PREPARE PRESERVE PRIMARY PRIOR PRIVILEGES PROCEDURE PUBLIC READ REAL REFERENCES RELATIVE RESTRICT REVOKE RIGHT ROLE
ROLLBACK ROWS SCHEMA SCROLL SECOND SECTION SELECT SET SHARD SMALLINT SOME SPACE SQLERROR SQLSTATE STATISTICS SUBSTRING SUM
TABLE TEMPORARY THEN TIME TO TOP TRAILING TRANSACTION TRANSLATE TRIM TRUE UNION UNIQUE UNKNOWN UPDATE UPPER USER USING
VALUES VARCHAR VARYING VIEW WHEN WHENEVER WHERE WITH WORK WRITE YEAR ZONE""".split())


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class ReservedWords(unittest.TestCase):
    def our_names(self):
        names = []
        for cls in ("src/Rush/Reading.cls", "src/Rush/Window.cls"):
            text = read(cls)
            names += re.findall(r"^Property (\w+) As", text, re.M)
            names.append(re.search(r"^Class Rush\.(\w+)", text, re.M).group(1))
        return names

    def test_none_of_our_table_or_column_names_is_a_reserved_word(self):
        names = self.our_names()
        self.assertIn("HourUtc", names)
        self.assertEqual([n for n in names if n.upper() in RESERVED], [])

    def test_the_hour_property_is_gone_from_the_class_and_from_every_statement(self):
        self.assertNotRegex(read("src/Rush/Reading.cls"), r"Property Hour\b")
        self.assertNotRegex(read("bridge/iris_backend.py"), r"\bHour\b")

    def test_the_sql_columns_the_backend_uses_exist_as_class_properties(self):
        props = set(re.findall(r"^Property (\w+) As", read("src/Rush/Reading.cls"), re.M))
        used = set(re.findall(r"INSERT INTO Rush\.Reading \(([^)]*)\)", read("bridge/iris_backend.py"))[0].replace(" ", "").split(","))
        self.assertTrue(used <= props, used - props)


class ProductFiles(unittest.TestCase):
    def test_after_start_script_is_made_executable_in_the_image(self):
        self.assertRegex(read("Dockerfile"), r"chmod 755 /home/irisowner/app/install/after-start\.sh")

    def test_data_folder_is_writable_by_any_container(self):
        self.assertRegex(read("Dockerfile"), r"chmod 777 /data")

    def test_gateway_waits_long_enough(self):
        self.assertIn("Server_Response_Timeout=900", read("webgateway/CSP.ini"))

    def test_web_application_covers_sub_paths_and_the_task_has_a_namespace(self):
        inst = read("src/Rush/Install.cls")
        self.assertIn('props("Recurse")', inst)
        self.assertIn("task.NameSpace", inst)
        self.assertEqual(__import__("json").loads(read("config/product_assumptions.json"))["webapp"]["recurse"], 1)

    def test_query_goes_through_a_stream_and_status_has_a_reason(self):
        api = read("src/Rush/API.cls")
        self.assertIn("%Stream.TmpCharacter", api)
        self.assertNotIn("query.%ToJSON())", api)
        self.assertIn('"OK"', api)

    def test_workflows_chmod_the_gateway_folder_before_compose_up_and_use_pipefail(self):
        for wf in (".github/workflows/ci.yml", ".github/workflows/discover.yml"):
            t = read(wf)
            self.assertLess(t.index("chmod -R a+rwX webgateway"), t.index("docker compose up"), wf)
        ci = read(".github/workflows/ci.yml")
        self.assertGreaterEqual(ci.count("shell: bash"), 4)

    def test_every_script_has_unix_line_endings_and_gitattributes_says_so(self):
        for rel in ("install/after-start.sh", "install/install.script", "install/discover-sql.script",
                    "install/discover-python.script", "scripts/ci/collect_discovery.sh", "scripts/ci/push_logs.sh"):
            with open(os.path.join(ROOT, rel), "rb") as f:
                self.assertNotIn(b"\r", f.read(), rel)
        ga = read(".gitattributes")
        for line in ("*.sh text eol=lf", "*.script text eol=lf", "*.cls text eol=lf", "data/organiser/*.csv -text"):
            self.assertIn(line, ga)

    def test_discovery_collects_the_extra_files_the_review_asked_for(self):
        t = read("scripts/ci/collect_discovery.sh")
        for name in ("16-image-config.txt", "17-sql-columns-direct.txt", "18-webgateway-log.txt", "11b-open-meteo-from-container.txt"):
            self.assertIn(name, t)
        self.assertIn("wait_ready.sh 120", t)
        self.assertIn("sys.path", read("install/discover-python.script"))
        self.assertIn("INFORMATION_SCHEMA.COLUMNS", read("install/discover-sql.script"))

    def test_push_logs_retries(self):
        self.assertIn("until git push", read("scripts/ci/push_logs.sh"))

    def test_docs_folder_has_no_broken_image_link(self):
        readme = read("README.md")
        for m in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", readme):
            if not m.startswith("http"):
                self.assertTrue(os.path.exists(os.path.join(ROOT, m)), m)


class KpiDebugStep(unittest.TestCase):
    """Round 4: one run must say why the product KPI value failed (FIRST-RUN-UNKNOWNS.md U8)."""

    def test_both_workflows_write_kpi_debug_into_the_folder_that_is_pushed(self):
        ci, disc = read(".github/workflows/ci.yml"), read(".github/workflows/discover.yml")
        self.assertIn("scripts/ci/kpi_debug.py logs", ci)
        self.assertIn("push_logs.sh logs stack", ci)
        self.assertIn("scripts/ci/kpi_debug.py discovery", disc)
        self.assertIn("push_logs.sh discovery discover", disc)
        for text in (ci, disc):
            self.assertIn("|| true", text.split("kpi_debug.py", 1)[1].split("\n", 1)[0])
        # runs even when the self check failed
        self.assertIn("if: always()", ci.split("KPI debug", 1)[1].split("Push logs", 1)[0])

    def test_variants_are_new_names_and_the_real_two_are_never_posted_again(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("kpi_debug", os.path.join(ROOT, "scripts", "ci", "kpi_debug.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        names = [n for n, _note, _body in mod.variants()]
        self.assertEqual(names, ["RushDbgA", "RushDbgB", "RushDbgC", "RushDbgD"])
        for _n, _note, body in mod.variants():
            self.assertNotIn(body["name"], mod.REAL)
            self.assertEqual(body["deepseeKpiSpec"]["cube"], "RushSupplierDelivery")

    def test_debug_script_and_class_exist_and_the_iris_script_loads_the_class(self):
        script = read("install/kpi-debug.script")
        self.assertIn("install/KpiDump.cls", script)
        cls = read("install/KpiDump.cls")
        self.assertIn("Class Rush.Debug.KpiDump", cls)
        for word in ("%DeepSee.ResultSet", "RushSupplierDelivery.Fact", "[Measures].Members"):
            self.assertIn(word, cls)
        self.assertIn("kpi-debug.txt", read("scripts/ci/kpi_debug.py"))

    def test_cube_names_its_count_measure_like_the_products_own_cubes(self):
        self.assertIn('countMeasureName="%COUNT"', read("src/Rush/Cube/SupplierDelivery.cls"))

    def test_python_probe_script_has_no_dunder_calls(self):
        self.assertNotIn("__str__", read("install/discover-python.script"))


if __name__ == "__main__":
    unittest.main()


class SetOwner(unittest.TestCase):
    def test_readme_holds_the_placeholder_once_and_no_user_name_is_assumed(self):
        t = read("README.md")
        placeholder = t.count("github.com/OWNER/")
        named = len(re.findall(r"git clone https://github[.]com/[A-Za-z0-9-]+/holiday-rush-desk", t))
        self.assertEqual(placeholder + named, 1)         # either still the placeholder, or set once by tools/set_owner.py

    def test_script_replaces_it_and_refuses_bad_names(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("set_owner", os.path.join(ROOT, "tools", "set_owner.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        text = "x"+chr(10)+"git clone https://github.com/OWNER/holiday-rush-desk"+chr(10)+"y"+chr(10)
        out = m.apply(text, "some-name")
        self.assertIn("git clone https://github.com/some-name/holiday-rush-desk", out)
        self.assertEqual(len(out) - len(text), len("some-name") - len("OWNER"))
        for bad in ("", "a b", "../x", "x" * 40, "-x"):
            with self.assertRaises(ValueError):
                m.apply(text, bad)
        with self.assertRaises(ValueError):
            m.apply(out, "again")


class IpmModule(unittest.TestCase):
    def test_every_xdata_block_is_well_formed_xml(self):
        """First run: a bare "" inside an attribute of the cube definition stopped the class compiling."""
        import glob, re
        import xml.etree.ElementTree as ET
        seen = 0
        for path in glob.glob(os.path.join(ROOT, "src", "**", "*.cls"), recursive=True):
            with open(path, encoding="utf-8") as f:
                text = f.read()
            for block in re.findall(r"XData [^\n]*XMLNamespace[^\n]*\r?\n\{\r?\n(.*?)\r?\n\}", text, flags=re.S):
                ET.fromstring(block)
                seen += 1
        self.assertGreaterEqual(seen, 1)

    def test_module_xml_is_well_formed_and_named(self):
        import xml.etree.ElementTree as ET
        m = ET.parse(os.path.join(ROOT, "module.xml")).getroot().find("./Document/Module")
        self.assertEqual((m.findtext("Name"), m.findtext("Version")), ("holiday-rush-desk", "0.1.0"))
        self.assertEqual(m.find("Resource").get("Name"), "Rush.PKG")
        self.assertEqual(m.find("CSPApplication").get("DispatchClass"), "Rush.API")

    def test_image_carries_module_xml_and_discovery_tries_to_load_it(self):
        self.assertIn("module.xml /home/irisowner/app/module.xml", read("Dockerfile"))
        c = read("scripts/ci/collect_discovery.sh")
        self.assertIn("19-ipm-load.txt", c)
        self.assertIn("|| true", c)

    def test_readme_does_not_claim_the_bonus_before_a_run(self):
        table = read("README.md").split("## Bonus table")[1].split("Not claimed")[0]
        self.assertNotIn("IPM", table)
        self.assertNotIn("Package Manager", table)
