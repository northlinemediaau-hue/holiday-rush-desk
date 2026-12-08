/// LAYER 2, NOT COMPILED YET. Written without InterSystems software to hand (see FIRST-RUN-UNKNOWNS.md U6, U7, U11).
/// The REST dispatch class of Holiday Rush Desk. It holds no logic: every /api/ path goes to the Python
/// service (bridge/service.py), and every other path serves the dashboard page from /home/irisowner/app/ui.
Class Rush.API Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

Parameter CHARSET = "utf-8";

Parameter UIROOT = "/home/irisowner/app/ui/";

XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
  <Route Url="/api/(.*)" Method="GET" Call="Api"/>
  <Route Url="/api/(.*)" Method="POST" Call="Api"/>
  <Route Url="/(.*)" Method="GET" Call="Static"/>
</Routes>
}

/// Forward to bridge.entry.handle(method, path, query_json) and write the answer.
ClassMethod Api(path As %String) As %Status
{
  Set sc = $$$OK
  Try {
    Set query = {}
    Set key = ""
    For {
      Set key = $ORDER(%request.Data(key))
      Quit:key=""
      Do query.%Set(key, $GET(%request.Data(key, 1)))
    }
    // %ToJSON() with no argument writes to the current device, so the query goes through a stream.
    Set qs = ##class(%Stream.TmpCharacter).%New()
    Do query.%ToJSON(qs)
    Set qjson = qs.Read(1000000)
    Set mod = ##class(%SYS.Python).Import("bridge.entry")
    Set out = {}.%FromJSON(mod.handle(%request.Method, "/api/"_path, qjson))
    Set code = out.status
    Set %response.Status = code_" "_$CASE(code, 200:"OK", 400:"Bad Request", 404:"Not Found", 405:"Method Not Allowed", 501:"Not Implemented", 503:"Service Unavailable", :"Error")
    Do out.body.%ToJSON()
  } Catch ex {
    Set %response.Status = "500 Internal Server Error"
    Write "{""error"":{""code"":""internal_error"",""message"":""", $ZCVT(ex.DisplayString(), "O", "JSON"), """}}"
  }
  Quit sc
}

/// Serve a file of the dashboard. An empty path means index.html. Paths with .. are refused.
ClassMethod Static(path As %String) As %Status
{
  Set:path="" path = "index.html"
  If (path["..") || ($EXTRACT(path) = "/") {
    Set %response.Status = "400 Bad Request"
    Quit $$$OK
  }
  Set file = ..#UIROOT_path
  If '##class(%File).Exists(file) {
    Set %response.Status = "404 Not Found"
    Quit $$$OK
  }
  Set ext = $ZCVT($PIECE(path, ".", *), "L")
  Set %response.ContentType = $CASE(ext, "html":"text/html", "js":"text/javascript", "css":"text/css", "json":"application/json",
                                    "svg":"image/svg+xml", "png":"image/png", "ico":"image/x-icon", :"application/octet-stream")
  Set stream = ##class(%Stream.FileBinary).%New()
  Do stream.LinkToFile(file)
  Do stream.OutputToDevice()
  Quit $$$OK
}

}
