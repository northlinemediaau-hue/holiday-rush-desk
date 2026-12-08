/// DEBUG ONLY. Not loaded by the install. scripts/ci/kpi_debug.py loads it into the SC namespace and runs Run(),
/// to write down what the product's cube really holds (facts, members and keys, measures, two MDX answers).
/// Every step is wrapped, so one failure does not hide the others.
Class Rush.Debug.KpiDump
{

ClassMethod Run()
{
  for name = "Facts", "Tables", "FactGroups", "Measures", "Members", "Answers", "ProductCode" {
    write !, "=== ", name, !
    try { do $classmethod($classname(), name) } catch ex { write "FAILED: ", ex.DisplayString(), ! }
  }
}

/// One SQL statement, printed as name=value pairs, at most max rows.
ClassMethod Sql(sql As %String, max As %Integer = 20)
{
  write "SQL: ", sql, !
  set st = ##class(%SQL.Statement).%New()
  set sc = st.%Prepare(sql)
  if $system.Status.IsError(sc) { write "prepare failed: ", $system.Status.GetErrorText(sc), ! quit }
  set rs = st.%Execute()
  if rs.%SQLCODE < 0 { write "SQLCODE ", rs.%SQLCODE, " ", rs.%Message, ! quit }
  set md = rs.%GetMetadata()
  set n = md.columns.Count()
  set rows = 0
  while rs.%Next() {
    set rows = rows + 1
    if rows > max { quit }
    set line = ""
    for i = 1:1:n { set line = line _ md.columns.GetAt(i).colName _ "=" _ rs.%GetData(i) _ " | " }
    write line, !
  }
  write "(rows shown: ", $select(rows > max: max, 1: rows), ")", !
}

/// One MDX query, printed with the result set's own text output.
ClassMethod Mdx(mdx As %String)
{
  write "MDX: ", mdx, !
  set rs = ##class(%DeepSee.ResultSet).%New()
  set sc = rs.%PrepareMDX(mdx)
  if $system.Status.IsError(sc) { write "prepare failed: ", $system.Status.GetErrorText(sc), ! quit }
  set sc = rs.%Execute()
  if $system.Status.IsError(sc) { write "execute failed: ", $system.Status.GetErrorText(sc), ! quit }
  do rs.%Print()
}

ClassMethod Facts()
{
  try { write "utils fact count: ", ##class(%DeepSee.Utils).%GetCubeFactCount("RushSupplierDelivery"), ! } catch ex { write "utils fact count failed: ", ex.DisplayString(), ! }
  do ..Sql("SELECT COUNT(*) AS facts FROM RushSupplierDelivery.Fact")
  do ..Sql("SELECT COUNT(*) AS shipments FROM SC_Data.SupplyShipment")
}

/// Every table the cube made, with up to 30 rows each: the dimension tables hold the member keys.
ClassMethod Tables()
{
  set st = ##class(%SQL.Statement).%New()
  set sc = st.%Prepare("SELECT TABLE_SCHEMA, TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA LIKE 'Rush%'")
  if $system.Status.IsError(sc) { write "prepare failed: ", $system.Status.GetErrorText(sc), ! quit }
  set rs = st.%Execute()
  set n = 0
  while rs.%Next() { set n = n + 1  set tab(n) = rs.%GetData(1) _ "." _ rs.%GetData(2) }
  for i = 1:1:n {
    write !, "--- table ", tab(i), !
    try { do ..Sql("SELECT TOP 30 * FROM " _ tab(i), 30) } catch ex { write "FAILED: ", ex.DisplayString(), ! }
  }
}

/// For every column of the fact table, how often each value occurs. Shows which member id each shipment got.
ClassMethod FactGroups()
{
  set st = ##class(%SQL.Statement).%New()
  set sc = st.%Prepare("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'RushSupplierDelivery' AND TABLE_NAME = 'Fact'")
  if $system.Status.IsError(sc) { write "prepare failed: ", $system.Status.GetErrorText(sc), ! quit }
  set rs = st.%Execute()
  set n = 0
  while rs.%Next() { set n = n + 1  set col(n) = rs.%GetData(1) }
  write "fact columns: ", n, !
  for i = 1:1:n {
    if $extract(col(i), 1, 2) = "Dx" || ($extract(col(i), 1, 2) = "Mx") {
      try { do ..Sql("SELECT " _ col(i) _ ", COUNT(*) AS n FROM RushSupplierDelivery.Fact GROUP BY " _ col(i), 10) } catch ex { write "FAILED: ", ex.DisplayString(), ! }
    }
  }
}

ClassMethod Measures()
{
  do ..Mdx("SELECT [Measures].Members ON 0 FROM [RushSupplierDelivery]")
  try {
    do ##class(%DeepSee.Utils).%GetCubeMeasures("RushSupplierDelivery", .list)
    set k = ""
    for { set k = $order(list(k)) quit:k = ""  write "measure ", k, " = ", $get(list(k)), ! }
  } catch ex { write "GetCubeMeasures failed: ", ex.DisplayString(), ! }
}

/// The members of each level, as the result set labels them. The next step shows the keys that conditions need.
ClassMethod Members()
{
  for dim = "supplier.[H1].[name]", "delivery.[H1].[status]", "committedOnTime.[H1].[status]", "requestedOnTime.[H1].[status]" {
    do ..Mdx("SELECT {[Measures].[%COUNT]} ON 0, [" _ $piece(dim, ".", 1) _ "]." _ $piece(dim, ".", 2, 3) _ ".Members ON 1 FROM [RushSupplierDelivery]")
  }
}

/// The answers a KPI needs: 994 on time of 1,667 delivered on the committed basis, and the same by the member key forms.
ClassMethod Answers()
{
  do ..Mdx("SELECT {[Measures].[%COUNT]} ON 0, {[committedOnTime].[H1].[status].&[OnTime],[committedOnTime].[H1].[status].&[Late]} ON 1 FROM [RushSupplierDelivery] %FILTER [delivery].[H1].[status].&[Delivered]")
  do ..Mdx("SELECT {[Measures].[%COUNT]} ON 0, {[delivery].[H1].[status].&[Delivered]} ON 1 FROM [RushSupplierDelivery]")
  do ..Mdx("SELECT {[Measures].[%COUNT]} ON 0, {[committedOnTime].[H1].[status].&[OnTime]} ON 1 FROM [RushSupplierDelivery] WHERE [delivery].[H1].[status].&[Delivered]")
}

/// The product's own method that fails, if its source can be read (it may be deployed without source).
ClassMethod ProductCode()
{
  set st = ##class(%SQL.Statement).%New()
  set sc = st.%Prepare("SELECT parent FROM %Dictionary.CompiledMethod WHERE Name = 'ExtractKpiValueToArray'")
  if $system.Status.IsError(sc) { write "prepare failed: ", $system.Status.GetErrorText(sc), ! quit }
  set rs = st.%Execute()
  while rs.%Next() {
    set id = rs.%GetData(1) _ "||ExtractKpiValueToArray"
    write "method ", id, !
    set m = ##class(%Dictionary.CompiledMethod).%OpenId(id)
    if '$isobject(m) { write "cannot open", ! continue }
    write "formal args: ", m.FormalSpec, !
    if $isobject(m.Implementation) { do m.Implementation.OutputToDevice() }
    write !
  }
}

}
