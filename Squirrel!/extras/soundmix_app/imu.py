# imu.py - the BMI270 accelerometer read straight over the keyboard's I2C bus.
#
# Why not M5.Imu: the firmware's Imu class takes the bus away from machine.I2C, so every keyboard read that follows fails with ENODEV and the
# driver's recovery eats ~100 ms (keys got lost: ENTER did nothing in the games).  Reading the sensor through the same machine.I2C object as the
# keyboard has no such side effect.  The accelerometer works without the sensor's 8 KB feature configuration (only motion features need it).
# (The same code is in m5tichy drivers/accel.py; this copy is used until the base is frozen into the firmware again.)

import struct

REG_DATA = 0x0C             # 6 bytes: x, y, z as little-endian int16
REG_ACC_CONF = 0x40
REG_ACC_RANGE = 0x41
REG_PWR_CONF = 0x7C
REG_PWR_CTRL = 0x7D
LSB_PER_G = 16384.0         # +-2 g range


class Imu:
    def __init__(self, i2c, addrs=(0x69, 0x68)):
        self.i2c = i2c
        self.addr = None
        for a in addrs:
            try:
                if i2c.readfrom_mem(a, 0x00, 1)[0] == 0x24:         # the BMI270's chip id
                    self.addr = a
                    break
            except OSError:
                pass
        if self.addr is None:
            raise OSError("BMI270 not found")
        self._buf = bytearray(6)
        i2c.writeto_mem(self.addr, REG_PWR_CONF, b"\x02")         # no advanced power saving
        i2c.writeto_mem(self.addr, REG_PWR_CTRL, b"\x04")         # accelerometer on, gyroscope and the rest off
        i2c.writeto_mem(self.addr, REG_ACC_CONF, b"\xA8")         # 100 Hz, normal filter, performance mode
        i2c.writeto_mem(self.addr, REG_ACC_RANGE, b"\x00")        # +-2 g

    def read(self):
        """(x, y, z) in g."""
        self.i2c.readfrom_mem_into(self.addr, REG_DATA, self._buf)
        x, y, z = struct.unpack("<hhh", self._buf)
        return x / LSB_PER_G, y / LSB_PER_G, z / LSB_PER_G

    def off(self):
        try:
            self.i2c.writeto_mem(self.addr, REG_PWR_CTRL, b"\x00")
        except OSError:
            pass
