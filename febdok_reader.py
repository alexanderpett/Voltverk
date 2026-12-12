"""Les nettstruktur og valgte tekniske data fra Febdoks FDWB-eksport."""
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET
import zlib


# Reject oversized input before building the XML tree (which includes report/curve data).
_MAX_FILE = 64 * 1024 * 1024
_MAX_XML = 128 * 1024 * 1024
_MAX_HEADER = 16 * 1024


class _PlantTree(ET.TreeBuilder):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.elements = 0

    def start(self, tag, attrs):
        self.depth += 1
        self.elements += 1
        if self.depth > 384 or self.elements > 1_500_000:
            raise ValueError("XML-strukturen i eksporten er for stor.")
        return super().start(tag, attrs)

    def end(self, tag):
        self.depth -= 1
        return super().end(tag)

    def doctype(self, name, pubid, system):
        raise ValueError("XML med dokumenttypedefinisjon støttes ikke.")


def _plant(path):
    with Path(path).open("rb") as stream:
        payload = stream.read(_MAX_FILE + 1)
    if len(payload) > _MAX_FILE:
        raise ValueError("FDWB-filen overstiger 64 MiB.")
    offset = payload.find(b"\x1f\x8b\x08", 0, _MAX_HEADER)
    if offset < 0 or offset % 2:
        raise ValueError("Ukjent FDWB-filformat. Velg en eksport fra Febdok.")
    try:
        header = payload[:offset].decode("utf-16-le")
    except UnicodeError as exc:
        raise ValueError("Ugyldig filhode i FDWB-eksporten.") from exc
    if "febdok" not in header.casefold():
        raise ValueError("Kjenner ikke igjen Febdok-filhodet.")
    gzip = zlib.decompressobj(zlib.MAX_WBITS | 16)
    try:
        xml = gzip.decompress(memoryview(payload)[offset:], _MAX_XML + 1)
    except zlib.error as exc:
        raise ValueError("Komprimerte data i FDWB-filen er skadet.") from exc
    if len(xml) > _MAX_XML:
        raise ValueError("Utpakket FDWB-fil overstiger 128 MiB.")
    if not gzip.eof or gzip.unused_data:
        raise ValueError("Ufullstendig FDWB-fil eller ekstra data etter eksporten.")
    try:
        root = ET.fromstring(xml, parser=ET.XMLParser(target=_PlantTree()))
    except (ET.ParseError, LookupError) as exc:
        raise ValueError("Ugyldig XML i Febdok-eksporten.") from exc
    if root.tag != "Plant":
        raise ValueError("Eksporten inneholder ingen lesbar anleggsmodell (Plant).")
    return root


def _names(text):
    return frozenset(text.split())


# Allowlist engineering data. The XML also carries contact registers, edit history,
# documents and manufacturer curves which are outside this import.
_FIELDS = _names("""
    DesignBasis LiveConductorArrangement SystemReferenceVoltage Ib PdefinedByI Un Pn
    NoOfLineConductors CosPhi UtilizationFactor DiversityFactor EarthElectrode
    EquipotentialBonding StationaryEquipment EarthingArrangement InstallationKind
    DistributionBoardOperation AmbientTemperature IncomingCircuitId MaxLoadingOfCables
    MaxLoadingOfProtectiveDevices ProtectiveDeviceI2LessIz IkMinGeneralFactor
    ProtectiveDeviceNonThermalTripping SelectCBsOnIcs SelectMCBsOnIcs JunctionBoxUsage
    TerminalNumber ShortCircuitAndEarthFaultProofLaid CircuitRequiresRCD ProtectedByClassII
    ProtectedByElectricalSeparation SecondarySideProtectedOnPrimarySide
    CableApplied CableAppliedLastModified Length NoOfParallelFeeders ActualConductorTemperature
    CurrentCarryingCapacity ProtectiveDeviceUsed ProtectiveDeviceLastModified
    ProtectiveDeviceFunction GtinNumber ManufacturerArticleNumber PoleUsage OperationalVoltage
    IsConfigurationControlSwitch RatedResidualReleaseCurrent RcdType TransformerApplied
    PrimaryWindingDownstream PrimaryWindingDowstream NeutralEarthed DataDefined FixedLoadType HasSocketOutlets
    BranchingLength DistanceToFirstLoad IntermediateLoadDistance NoOfLoads
    ProtectiveDeviceAtEachLoad StartingCurrentRatio
    Efficiency StartCurrentRatio StartingTime TeTime
""")
_LAYING = _names("DesignBasis AmbientTemperature UserCorrectionFactor") | {
    f"WiringCode{i}" for i in range(1, 10)
}
_SETTINGS = _names("""
    LFunctionApplied ThermalSetValue ThermalSetValueMin ThermalSetValueMax ThermalSettingStatus
    ThermalTimeDelay ThermalTimeDelayMin ThermalTimeDelayMax SFunctionApplied ShortTimeSetValue
    ShortTimeSetValueMin ShortTimeSetValueMax ShortTimeSettingStatus ShortTimeTimeDelay
    ShortTimeTimeDelayMin ShortTimeTimeDelayMax SI2tFunctionApplied ShortTimeI2tTimeDelay
    ShortTimeI2tTimeDelayMin ShortTimeI2tTimeDelayMax IFunctionApplied InstantaneousSetValue
    InstantaneousSetValueMin InstantaneousSetValueMax InstantaneousSettingStatus
    InstantaneousTimeDelay InstantaneousTimeDelayMax InstantaneousTimeDelayMin
""")
_CABLE = _names("""
    Guid LastModified ArticleNumber CableId CableKind CableType Manufacturer CenelecCode
    LineConductorCsa LineConductorMaterial PEConductorCsa PEConductorMaterial
    NConductorCsa NConductorMaterial InsulationMaterial MaxOperationalTemperature
    MaxShortCircuitTemperature MaxVoltageLevel NoOfLiveConductors NoOfLiveCoresInCable
    ExternalPEConductorCsa ExternalPEConductorMaterial ExternalPEConductorDistance
    Rpos Lpos RPE LPE R0N L0N R0PEN L0PEN RLineLineConductors LLineLineConductors
    RLineNConductors LLineNConductors RLinePEConductors LLinePEConductors
    GmdLineConductor GmdLineLineConductors GmdLineLineConductorsGroup GmdLineNConductors
    GmdLinePEConductors GmdNConductor GmdPEConductor LiveConductorsCentreDistance
    CableOuterDiameter ConductorEquivalentDiameter ConductorInsulationThickness
    ConductorNumberOfStrands ConductorShape ScreenAvailable ScreenDiameter
    CableArmourArea CableArmourDiameter CableCapasitance DefinitionType ImpedanceManuallyCalculated
""")
_DEVICE = _names("""
    Guid LastModified Manufacturer BreakerClass InRCD PerformanceClass RatedInProtection
    TrippingClass TrippingCurveDesignation
""") | {prefix + poles for prefix in ("ArtNo", "EanNo") for poles in ("1p", "1pN", "2p", "3p", "3pN", "4p")}
_UNIT = _names("Guid Type Standard Manufacturer LastModified")
_TRANSFORMER = _names("""
    TransformerGUID TransformerManufacturer TransformerTypeDesignation RatedTotalPower
    RatedVoltagePrimary RatedVoltageSecondary VectorGroup ShortCircuitVoltageR
    ShortCircuitVoltageX R0Rpos X0Xpos MagnetizingCurrent LastModified ArticleNumber
""")
_CRITERIA = _names("""
    VoltageDropWarningLevelTotal VoltageDropWarningLevelDistributor
    VoltageDropBasedOnAggregatetLoadCurrents VoltageDropBasedOnActualConductorTemperature
    CfactorsUsage PlantInsulationMonitoring PlantInsulationMonitoringRatedResidualIn
    UpsCalculationMethod UpsI2tCalculationMethod TransformerCalculationMethod BtsCheckMethod
    InAmbientTemperatureAdjustment K2S2CalculationMethod IcCheckMethod IpeakCheckMethod
    ProtectiveDevicePoleCheckMethod
""")
_NETWORK = _names("""
    DesignBasis LiveConductorArrangement SystemEarthingArrangement SystemVoltage ActualSystemVoltage
    SystemFrequency Ik3pMax Ik2pMax Ik1pMax Ij1pMax Ik2pMin Ik1pMin Ij1pMin
    CosphiIk3pMax CosphiIk2pMax CosphiIk1pMax CosphiIj1pMax CosphiIk2pMin
    CosphiIk1pMin CosphiIj1pMin DataDefined NetCurrentsByUtility
""")


def _fields(node, allowed):
    result = {}
    if node is None:
        return result
    for child in node:
        if child.tag not in allowed:
            continue
        value = (child.text or "").strip()
        if len(child) or (child.tag in result and value != result[child.tag]):
            raise ValueError(f"Motstridende eller uventet felt {child.tag} i {node.tag}.")
        if value:
            result[child.tag] = value
    return result


def _prefixed(prefix, values):
    return {f"{prefix}/{key}": value for key, value in values.items()}


def _catalog(rows, key_fields):
    indexed = {}
    for fields in rows:
        key = tuple(fields.get(k, "") for k in key_fields)
        if not all(key):
            continue
        # An ambiguous identity is unresolved equipment, just like a missing revision.
        # Do not choose a definition based on the order of the catalog.
        if key in indexed and indexed[key] != fields:
            indexed[key] = {}
        else:
            indexed[key] = fields
    return indexed


def _product_catalogs(plant):
    by_revision = ("Guid", "LastModified")
    cables = _catalog((_fields(n, _CABLE) for n in plant.findall("CableInPlant/CableApplied/CableUsed")),
                      by_revision)
    units = {
        kind: _catalog((_fields(n, _UNIT) for n in plant.findall(f"{kind}List/{kind}")), ("Guid",))
        for kind in ("BreakerUnit", "TrippingUnit")
    }
    device_rows = []
    for device in plant.findall("ProtectiveDevicesInPlant/PDApplied"):
        fields = _fields(device, _DEVICE)
        for kind, options in units.items():
            unit_id = (device.findtext(f"{kind}/Guid") or "").strip()
            if unit_id:
                fields.update(_prefixed(kind, options.get((unit_id,)) or {"Guid": unit_id}))
        device_rows.append(fields)
    devices = _catalog(device_rows, by_revision)
    transformers = _catalog(
        (_fields(n, _TRANSFORMER) for n in plant.findall("TransformersInPlant/TransformerApplied/UserTransformer")),
        ("TransformerGUID",),
    )
    return {
        "CircuitCable": (("CableApplied", "CableAppliedLastModified"), cables),
        "CircuitProtectiveDevice": (("ProtectiveDeviceUsed", "ProtectiveDeviceLastModified"), devices),
        "CircuitTransformer": (("TransformerApplied",), transformers),
    }


def _ordered(node, tag):
    """Index is local to an owner. Never infer order from labels or document position."""
    children = node.findall(tag)
    try:
        ordered = sorted((int(c.findtext("Index", "")), i, c) for i, c in enumerate(children))
    except ValueError as exc:
        raise ValueError(f"Ugyldig indeks for {tag}.") from exc
    if [index for index, _, _ in ordered] != list(range(len(children))):
        raise ValueError(f"Ufullstendig rekkefølge eller gjentatt indeks for {tag}.")
    return [child for _, _, child in ordered]


def read_fdwb(path):
    """Return a standalone study with its root, ordered circuits and revision-bound products.

    Source field values are strings. Missing values and products stay missing. An object's
    guid identifies the object instance, not the manufacturer's product.
    """
    plant = _plant(path)
    boards = plant.findall("StartDistributionBoard")
    if len(boards) != 1:
        raise ValueError("FDWB-eksporten må inneholde én starttavle.")
    catalogs = _product_catalogs(plant)
    seen = set()
    circuits = []
    kinds = Counter()
    owner_count = 0

    def record(node):
        identity = _fields(node, {"Guid", "ReferenceDesignation", "Description"})
        guid = identity.get("Guid")
        if not guid or guid in seen:
            raise ValueError(f"Manglende eller gjentatt objekt-ID for {node.tag}.")
        seen.add(guid)
        data = _fields(node, _FIELDS)
        if ("PrimaryWindingDownstream" in data and "PrimaryWindingDowstream" in data
                and data["PrimaryWindingDownstream"] != data["PrimaryWindingDowstream"]):
            raise ValueError("Motstridende opplysninger om transformatorens viklingsretning.")
        for prefix, keys in (("LayingConfiguration", _LAYING), ("NormalSettings", _SETTINGS)):
            nested = node.find(prefix)
            if nested is not None:
                data.update(_prefixed(prefix, _fields(nested, keys)))
        product = {}
        if node.tag in catalogs:
            key_fields, catalog = catalogs[node.tag]
            product = catalog.get(tuple(data.get(k, "") for k in key_fields), {})
        return {"guid": guid, "type": node.tag, "reference": identity.get("ReferenceDesignation", ""),
                "description": identity.get("Description", ""), "fields": data, "product": product}

    def visit(owner, owner_guid):
        nonlocal owner_count
        owner_count += 1
        lists = owner.findall("DbCircuits")
        if len(lists) != 1 or any(c.tag != "Circuit" for c in lists[0]):
            raise ValueError(f"Uventet kursliste i {owner.tag}.")
        for index, circuit in enumerate(_ordered(lists[0], "Circuit")):
            route = record(circuit)
            route.update(owner_guid=owner_guid, index=index, elements=[])
            circuits.append(route)
            wrappers = _ordered(circuit, "CircuitElement")
            for wrapper in wrappers:
                elements = [n for n in wrapper if n.tag not in {"ElementType", "Index"}]
                if len(elements) != 1 or elements[0].tag != wrapper.findtext("ElementType"):
                    raise ValueError("Kursens elementtype samsvarer ikke med innholdet.")
                element = elements[0]
                item = record(element)
                route["elements"].append(item)
                kinds[element.tag] += 1
                if element.find("DbCircuits") is not None:
                    visit(element, item["guid"])

    root = record(boards[0])
    visit(boards[0], root["guid"])
    for tag, actual in (("TotalNumberOfDistributors", owner_count),
                        ("TotalNumberOfCircuits", len(circuits))):
        value = plant.findtext(tag)
        if value is not None and value.strip() != str(actual):
            raise ValueError(f"Antallet i {tag} stemmer ikke med nettstrukturen.")
    return {
        "root": root, "circuits": circuits, "network": _fields(plant.find("LowVoltageNetwork"), _NETWORK),
        "criteria": _fields(plant.find("PlantDesignCriteriaData"), _CRITERIA),
        "version": (plant.findtext("PlantMetaData/FebDokVersion") or "").strip(),
        "plant_guid": (plant.findtext("PlantMetaData/Guid") or "").strip(),
        "counts": {"owners": owner_count, "circuits": len(circuits), "elements": sum(kinds.values()),
                   "unique_guids": len(seen), "by_element_type": dict(kinds)},
    }
