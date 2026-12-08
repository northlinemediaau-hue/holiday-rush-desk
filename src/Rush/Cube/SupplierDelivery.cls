/// LAYER 2, compiled and run on a GitHub runner (FIRST-RUN-UNKNOWNS.md U8). A business intelligence cube over supply shipments with
/// two on-time levels: against the committed date and against the requested date. The KPIs in product/kpi/*.json read it.
/// The count measure is named %COUNT, as in the product's own cubes (a KPI with kpiMeasure %COUNT fails otherwise). Level member keys are OnTime and Late. Shipments that have not arrived have no member there (null key).
Class Rush.Cube.SupplierDelivery Extends %DeepSee.CubeDefinition
{

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube name="RushSupplierDelivery" displayName="Rush supplier delivery" sourceClass="SC.Data.SupplyShipment" countMeasureName="%COUNT" bucketSize="1" bitmapChunkInMemory="0" precompute="0" disabled="false">
  <dimension name="supplier" displayName="Supplier" hasAll="false" allCaption="All suppliers">
    <hierarchy name="H1">
      <level name="name" displayName="Supplier" sourceExpression="##class(Rush.Util).SupplierName(%source.supplierId)" />
    </hierarchy>
  </dimension>
  <dimension name="delivery" displayName="Delivery" hasAll="false">
    <hierarchy name="H1">
      <level name="status" displayName="Status" sourceExpression="$SELECT(%source.actualTimeOfArrival=&quot;&quot;:&quot;InTransit&quot;,1:&quot;Delivered&quot;)" />
    </hierarchy>
  </dimension>
  <dimension name="committedOnTime" displayName="On time, committed date" hasAll="false">
    <hierarchy name="H1">
      <level name="status" displayName="Status" sourceExpression="##class(Rush.Util).DaysLate(%source.committedTimeOfArrival,%source.actualTimeOfArrival)" rangeExpression="(,0]:OnTime;(0,):Late;" />
    </hierarchy>
  </dimension>
  <dimension name="requestedOnTime" displayName="On time, requested date" hasAll="false">
    <hierarchy name="H1">
      <level name="status" displayName="Status" sourceExpression="##class(Rush.Util).DaysLate(%source.requestedTimeOfArrival,%source.actualTimeOfArrival)" rangeExpression="(,0]:OnTime;(0,):Late;" />
    </hierarchy>
  </dimension>
</cube>
}

}
