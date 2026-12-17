from can.listener import Listener
from instrument_logger import Instrument

# For documentation of IDs see:
# http://wakespeed.com/Wakespeed%20%20Communications%20and%20Configuration%20Guide%20v2.5.0-BETA.pdf
# http://www.rv-c.com/sites/rv-c.com/files/RV-C%20FullLayer-05-14-22_0.pdf
# https://www.ceniehoff.com/Documents/Ctrl_Hyperlink/TG39_uid252021133122.pdf
# https://tajhizkala.ir/doc/SAE/SAE-J1939-2007.pdf
# https://continuouswave.com/whaler/reference/PGN.html
# https://github.com/ttlappalainen/NMEA2000

#RV-C
CHARGER_STATUS =                            0x1FFC7
CHARGER_STATUS_2 =                          0x1FEA3
CHARGER_EQUALIZATION_STATUS =               0x1FF99
DM_RV =                                     0x1FECA

RVC_MASK = 0b00001111111111111111100000000
RVC_SHIFT = 8

#J1939 Status
ALTERNATOR_INFORMATION_MESSAGE =            0xFED5
J1939_MASK = 0b00000111111111111111100000000
J1939_SHIFT = 8

#NMEA-2000
NMEA_MASK = 0b00001111111111111111100000000
NMEA_SHIFT = 8

NMEA_ENGINE_PARAMETERS_RAPID_UPDATE =       0x1F200
NMEA_DC_DETAILED_STATUS =                   0x1F212
NMEA_CHARGER_STATUS =                       0x1F213
NMEA_BATTERY_STATUS =                       0x1F214
NMEA_CHARGER_CONFIGURATION_STATUS =         0x1F216
NMEA_BATTERY_CONFIGURATION_STATUS =         0x1F219
NMEA_CONVERTER_STATUS =                     0x1F306

# RV-C CHARGER_STATUS operating state (byte 6).
# https://www.rvia.org/rv-c/1631/editorial-error-chargerstatus
OPERATING_STATES = {
    0: 'Disabled',
    1: 'Not charging',
    2: 'Bulk',
    3: 'Absorption',
    4: 'Overcharge',
    5: 'Equalize',
    6: 'Float',
    7: 'Constant voltage/current',
}


def _uint16(data, start):
    """Little-endian 16-bit value at data[start:start+2], or None when the
    sender marks it "not available" or "error" (0xFFFF, 0xFFFE) or the frame
    is too short."""
    if len(data) < start + 2:
        return None
    value = int.from_bytes(data[start:start + 2], 'little')
    if value >= 0xFFFE:
        return None
    return value


def _uint8(data, index):
    """Byte at data[index], or None when it is "not available" or "error"
    (0xFF, 0xFE) or the frame is too short."""
    if len(data) <= index:
        return None
    value = data[index]
    if value >= 0xFE:
        return None
    return value



class WakespeedMonitor(Listener, Instrument):

    def __init__(self):

        # Every value is None until a frame provides it, and goes back to
        # None when the Wakespeed reports it as not available. Field drive
        # is the exception: it keeps its last value (see
        # translateMessageAndUpdate). None is written as an empty string by
        # getmeasurement.

        #RV-C CHARGER STATUS
        self.charge_voltage_target = None
        self.charge_current_target = None
        self.operating_state = None

        #RV-C CHARGER STATUS_2
        self.charging_voltage = None
        self.charging_current = None
        self.charger_temperature = None

        #J1939 ALTERNATOR_INFORMATION_MESSAGE
        self.alternator_speed = None

        #NMEA ENGINE_PARAMETERS_RAPID_UPDATE
        self.engine_speed = None

        #NMEA CHARGER_CONFIGURATION_STATUS
        # #traditionally current command limit %, but wakespeed uses for field drive
        # https://github.com/victronenergy/venus/issues/779#issuecomment-773434948
        self.field_drive = None


    @property
    def name(self) -> str:
        """Required for Instrument"""
        return "ws-can"


    @property
    def allmeasurements(self) -> 'dict':
        """Required for Instrument"""
        all_meas = {}
        for param in self.parameters:
            all_meas[param] = self.getmeasurement(param)
        return all_meas
    
    @property
    def parameters(self) -> 'list[str]':
        """Required for Instrument"""
        return [
            self.name + '.CVT.V',
            self.name + '.CCT.A',
            self.name + '.CV.V',
            self.name + '.CC.A',
            self.name + '.Alternator Temperature.C',
            self.name + '.Alternator Speed.RPM',
            self.name + '.Engine Speed.RPM',
            self.name + '.Field Drive.%',
            # Added after the columns above so their order is unchanged.
            self.name + '.State.string']

    def getmeasurement(self, name: str) -> str:
        """Required for Instrument. An empty string means no value: nothing
        received yet, or the Wakespeed reports the value as not available
        (field drive instead keeps its last value)."""
        values = {
            self.name + '.CVT.V': self.charge_voltage_target,
            self.name + '.CCT.A': self.charge_current_target,
            self.name + '.CV.V': self.charging_voltage,
            self.name + '.CC.A': self.charging_current,
            self.name + '.Alternator Temperature.C': self.charger_temperature,
            self.name + '.Alternator Speed.RPM': self.alternator_speed,
            self.name + '.Engine Speed.RPM': self.engine_speed,
            self.name + '.Field Drive.%': self.field_drive,
            self.name + '.State.string': self.operating_state,
        }
        value = values.get(name)
        return '' if value is None else str(value)


    def on_message_received(self, msg):
        """Requiremed method for Listener"""
        self.translateMessageAndUpdate(msg)

    def __call__(self, msg):
        """method for Listener"""
        self.on_message_received(msg)


    def translateMessageAndUpdate(self, message):
        data = message.data

        #Extract RVC DGN
        dgn = (message.arbitration_id & RVC_MASK) >> RVC_SHIFT

        if dgn == CHARGER_STATUS:
            raw = _uint16(data, 1)
            self.charge_voltage_target = None if raw is None else round(0.05 * raw, 2)
            raw = _uint16(data, 3)
            self.charge_current_target = None if raw is None else round(-1600 + 0.05 * raw, 2)
            raw = _uint8(data, 6)
            if raw is None:
                self.operating_state = None
            else:
                self.operating_state = OPERATING_STATES.get(raw, 'Unknown (' + str(raw) + ')')

        if dgn == CHARGER_STATUS_2:
            raw = _uint16(data, 3)
            self.charging_voltage = None if raw is None else round(0.05 * raw, 2)
            raw = _uint16(data, 5)
            self.charging_current = None if raw is None else round(-1600 + 0.05 * raw, 2)
            raw = _uint8(data, 7)
            self.charger_temperature = None if raw is None else round(-40 + 1.0 * raw, 1)

        #Extract J1939 PGN
        pgn = (message.arbitration_id & J1939_MASK) >> J1939_SHIFT

        if pgn == ALTERNATOR_INFORMATION_MESSAGE:
            raw = _uint16(data, 0)
            self.alternator_speed = None if raw is None else round(0.5 * raw, 1)

        #Extract NMEA PGN
        pgn = (message.arbitration_id & NMEA_MASK) >> NMEA_SHIFT

        if pgn == NMEA_ENGINE_PARAMETERS_RAPID_UPDATE:
            raw = _uint16(data, 1)
            self.engine_speed = None if raw is None else round(0.25 * raw, 2)

        if pgn == NMEA_CHARGER_CONFIGURATION_STATUS:
            # The Wakespeed sends this PGN in several forms; only the one
            # that carries the field drive updates it, so a frame without it
            # leaves the last value in place.
            raw = _uint8(data, 5)
            if raw is not None:
                self.field_drive = round(1.0 * raw)
