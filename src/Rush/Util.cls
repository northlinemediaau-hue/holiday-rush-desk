/// LAYER 2, compiled and run on a GitHub runner. Helpers used by the cube and the setup.
Class Rush.Util
{

/// Whole days between the promised timestamp and the arrival timestamp, both text "YYYY-MM-DD HH:MM:SS".
/// Empty when the shipment has not arrived. 0 or less means on time (the same rule as core/ontime.py: arrival DAY on or before promised DAY).
ClassMethod DaysLate(promised As %String, actual As %String) As %Integer
{
  Quit:(promised="")||(actual="") ""
  Quit $ZDATEH($PIECE(actual, " "), 3) - $ZDATEH($PIECE(promised, " "), 3)
}

/// Supplier name for the cube's supplier level (falls back to the id).
ClassMethod SupplierName(id As %String) As %String
{
  Quit:id="" "(none)"
  &sql(SELECT name INTO :name FROM SC_Data.Supplier WHERE uid = :id)
  Quit $SELECT(SQLCODE=0:name, 1:id)
}

/// Build the cube after the data is loaded. Safe to call again.
ClassMethod BuildCube() As %Status
{
  Quit ##class(%DeepSee.Utils).%BuildCube("RushSupplierDelivery", 1, 0)
}

}
