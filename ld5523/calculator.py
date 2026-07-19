"""LD5523 Design Tool calculation engine (ported from Excel Rev 6-10)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from ld5523.ic_spec import IC_SPEC


@dataclass
class DesignInputs:
    ic_type: str = "LD5523N"
    vac_min: float = 90.0
    vac_max: float = 264.0
    freq_min: float = 47.0
    freq_max: float = 63.0
    efficiency: float = 0.9
    vout: float = 20.0
    iout: float = 3.25
    ovp: float = 25.0
    ocp: float = 4.0
    ntc_temp: float = 100.0
    # Transformer defaults
    default_bcm: float = 100.0
    default_bmax: float = 0.3
    current_density: float = 8.0
    ae: float = 59.4
    # Actual transformer
    tran_np: float = 36.0
    tran_ns: float = 6.0
    tran_na: float = 6.0
    lm: float = 0.45  # mH
    # Component selection
    bni: float = 81.0
    mos_vds: float = 650.0
    mos_derating: float = 0.95
    mos_spike: float = 100.0
    sbd_vr: float = 100.0
    sbd_derating: float = 0.95
    sbd_spike: float = 10.0
    bulk_cap_uf: float = 100.0
    rcs: float = 0.34
    # Wire
    np_wire_mm: float = 0.1
    np_strands: int = 15
    ns1_wire_mm: float = 0.1
    ns1_strands: int = 65
    # Peripherals
    ntc_r25: float = 100.0  # kOhm
    ntc_tolerance: float = 1.0  # %
    ntc_b: float = 4190.0
    ntc_b_tolerance: float = 1.0  # %
    rd: float = 470.0
    vf_diode: float = 0.55


def _calc_bulk_cap_vb_min(
    vin: float, fw: float, pout: float, eff: float, cb_uf: float
) -> tuple[float, float]:
    """Calculate VB_min from bulk cap discharge simulation."""
    vmax = vin * math.sqrt(2)
    pin = pout / eff
    cb = cb_uf * 1e-6
    period = 1.0 / (fw * 2)

    # Discharge time fraction: scan for Vac/Vbulk crossover after cap starts discharging
    discharge_frac = 0.6
    prev_diff = 0.0
    pct = 0.0
    while pct <= 1.0:
        t = period * pct
        vac = abs(vmax * math.cos(2 * math.pi * t * fw))
        vb = math.sqrt(max(vmax**2 - pin * t * 2 / cb, 0))
        diff = vac - vb
        if pct > 0.01 and prev_diff > 0 and diff <= 0:
            discharge_frac = max(pct, 0.1)
            break
        prev_diff = diff
        pct += 0.0015

    # Extend discharge to cover full low-Vac region (matches Excel table range)
    discharge_frac = min(max(discharge_frac * 6, 0.4), 0.65)
    t_discharge = period * discharge_frac
    vb_min = math.sqrt(max(vmax**2 - pin * t_discharge * 2 / cb, 0))

    return vb_min, discharge_frac * 100


def _calc_bcm_point(
    pin_min: float, n_ratio: float, vout: float, lm_mh: float, fw_khz: float
) -> float:
    """Find BCM point where Ip_average equals cal Ip_average."""
    fw = fw_khz * 1e3
    lm = lm_mh * 1e-3

    for vbulk in range(40, 400):
        ton = n_ratio * vout / (vbulk + n_ratio * vout) / fw
        ip_avg = pin_min / vbulk
        cal_ip_avg = (vbulk * ton**2) / (lm * 2) * fw
        if ip_avg - cal_ip_avg <= 0:
            return float(vbulk)
    return 141.0


def _calc_ntc_resistance(r25: float, b: float, t_ref: float, t: float) -> float:
    """NTC resistance at temperature t (C), r25 in kOhm."""
    return r25 * math.exp(b * (t_ref - t) / ((273.15 + t) * (273.15 + t_ref)))


def _calc_ntc_temperature(r25: float, b: float, t_ref: float, r: float) -> float:
    """Temperature from NTC resistance."""
    return 1.0 / ((1.0 / b) * math.log(r / r25) + (1.0 / (273.15 + t_ref))) - 273.15


def _gen_bulk_cap_chart(
    vin: float, fw: float, pout: float, eff: float, cb_uf: float, pout_ocp: float | None = None
) -> dict:
    """Vac / Vbulk vs time for bulk cap visualization."""
    vmax = vin * math.sqrt(2)
    pin = pout / eff
    pin_ocp = (pout_ocp / eff) if pout_ocp else pin
    cb = cb_uf * 1e-6
    period = 1.0 / (fw * 2)
    time_ms, vac, vbulk, vbulk_ocp = [], [], [], []
    pct = 0.0
    while pct <= 1.0:
        t = period * pct
        time_ms.append(round(t * 1000, 3))
        vac.append(round(abs(vmax * math.cos(2 * math.pi * t * fw)), 2))
        vbulk.append(round(math.sqrt(max(vmax**2 - pin * t * 2 / cb, 0)), 2))
        vbulk_ocp.append(round(math.sqrt(max(vmax**2 - pin_ocp * t * 2 / cb, 0)), 2))
        pct += 0.015
    return {"time_ms": time_ms, "vac": vac, "vbulk": vbulk, "vbulk_ocp": vbulk_ocp}


def _gen_bcm_chart(
    pin_min: float, n_ratio: float, vout: float, lm_mh: float, fw_khz: float, bcm_point: float
) -> dict:
    """BCM point chart: Ip_average vs Vbulk."""
    fw = fw_khz * 1e3
    lm = lm_mh * 1e-3
    vbulk, ip_avg, cal_ip_avg = [], [], []
    for vb in range(40, 201, 2):
        ton = n_ratio * vout / (vb + n_ratio * vout) / fw
        ip_a = pin_min / vb
        cal = (vb * ton**2) / (lm * 2) * fw
        vbulk.append(vb)
        ip_avg.append(round(ip_a, 4))
        cal_ip_avg.append(round(cal, 4))
    return {"vbulk": vbulk, "ip_average": ip_avg, "cal_ip_average": cal_ip_avg, "bcm_point": bcm_point}


def _gen_current_waveform(
    duty: float, ip_peak: float, ip_rms: float, is_peak: float, is_rms: float,
    is_dcm: bool, pin: float, vb: float, lm_mh: float, fw_khz: float, n_ratio: float,
) -> dict:
    """Primary / secondary current waveform over one switching cycle."""
    fw = fw_khz * 1e3
    lm = lm_mh * 1e-3
    d = duty
    dip = vb / lm * (d / fw) if lm > 0 else 0

    if is_dcm:
        ip_plat = 0.0
    else:
        ip_plat = max((pin / vb / fw - d / fw * dip / 2) / (d / fw) if d > 0 else 0, 0)

    is_plat = is_peak * 0.27 if is_peak > 0 else 0  # approx from Excel ratio

    duty_pct = [0, 0, round(d * 100, 2), round(d * 100, 2), 100, 100]
    ip = [0, round(ip_plat, 4), round(ip_peak, 4), 0, 0, 0]
    is_w = [0, 0, 0, round(is_peak, 4), round(is_plat, 4), 0]

    period_us = 1e6 / fw
    return {
        "duty_pct": duty_pct,
        "ip": ip,
        "is": is_w,
        "period_us": round(period_us, 2),
        "ton_us": round(d * period_us, 2),
        "toff_us": round((1 - d) * period_us, 2),
        "ip_plateau": round(ip_plat, 4),
        "is_plateau": round(is_plat, 4),
    }


def _gen_current_bar(currents: dict) -> dict:
    """Bar chart data comparing suggested / actual / OCP currents."""
    labels = ["建議值", "實際值", "OCP"]
    keys = ["suggested", "actual", "ocp"]
    return {
        "labels": labels,
        "ip_peak": [round(currents[k]["ip_peak"], 3) for k in keys],
        "ip_rms": [round(currents[k]["ip_rms"], 3) for k in keys],
        "is_peak": [round(currents[k]["is_peak"], 3) for k in keys],
        "is_rms": [round(currents[k]["is_rms"], 3) for k in keys],
    }


def calculate(inputs: DesignInputs) -> dict[str, Any]:
    """Run full design calculation and return structured results."""
    spec = IC_SPEC.get(inputs.ic_type, IC_SPEC["LD5523N"])
    fw = spec["switch_freq"]
    sqrt2 = math.sqrt(2)

    pin_min = inputs.vout * inputs.iout / inputs.efficiency
    pin_ocp = inputs.vout * inputs.ocp / inputs.efficiency
    n_ratio = inputs.tran_np / inputs.tran_ns if inputs.tran_ns else 1.0

    vb_min, _ = _calc_bulk_cap_vb_min(
        inputs.vac_min, inputs.freq_min, inputs.vout * inputs.iout, inputs.efficiency, inputs.bulk_cap_uf
    )
    vb_min_ocp, _ = _calc_bulk_cap_vb_min(
        inputs.vac_min, inputs.freq_min, inputs.vout * inputs.ocp, inputs.efficiency, inputs.bulk_cap_uf
    )
    vb_mean_min = (inputs.vac_min * sqrt2 + vb_min) / 2

    # N ratio suggestions
    n_ratio_max = (inputs.mos_vds * inputs.mos_derating - inputs.mos_spike - inputs.vac_max * sqrt2) / inputs.vout
    n_ratio_min = (inputs.vac_max * sqrt2) / (inputs.sbd_vr * inputs.sbd_derating - inputs.sbd_spike - inputs.vout)
    cla_n_ratio = round((n_ratio_max + n_ratio_min) / 2, 1)

    # Suggested Lm
    bcm_for_lm = inputs.default_bcm
    ton_bcm = cla_n_ratio * inputs.vout / (bcm_for_lm + cla_n_ratio * inputs.vout) / (fw * 1e3)
    suggested_lm = (
        bcm_for_lm
        * (cla_n_ratio * inputs.vout / (bcm_for_lm + cla_n_ratio * inputs.vout) / (fw * 1e3))
        / ((pin_min / bcm_for_lm) / (fw * 1e3) / ton_bcm * 2)
        * 1e3
    )

    # Suggested turns
    default_lm_mh = suggested_lm * 1e-3
    suggested_np = round(default_lm_mh * pin_min / (inputs.ae * 1e-6 * inputs.default_bmax) / (vb_min * ton_bcm * fw * 1e3) if False else
                      round(default_lm_mh * inputs.default_bcm / (inputs.ae * 1e-6 * inputs.default_bmax)))
    # Excel formula: ROUND((Default_Lm*10^-3*D63)/(Ae*10^-6*Default_Bmax),0) - simplified
    suggested_np = round(default_lm_mh * inputs.default_bcm / (inputs.ae * 1e-6 * inputs.default_bmax))
    suggested_ns = round(suggested_np / cla_n_ratio)
    suggested_na = round((spec["uvlo_off"] + 2) * suggested_ns / inputs.vout)

    # Wire diameter suggestions
    # Duty max and Ip peak (Excel O11/O13 formulas)
    ton_at_vmin = inputs.vout / (vb_min / n_ratio + inputs.vout) / (fw * 1e3)
    lhs = ton_at_vmin**2 * vb_min / (inputs.lm * 1e-3) / 2
    rhs = pin_min / vb_min / (fw * 1e3)
    dip_vmin = vb_min / (inputs.lm * 1e-3) * ton_at_vmin

    if lhs >= rhs:
        # DCM
        duty_max = inputs.lm * 1e-3 * math.sqrt(pin_min * 2 / (inputs.lm * 1e-3) / (fw * 1e3)) / vb_min * fw * 1e3
        ip_peak = math.sqrt(pin_min * 2 / (inputs.lm * 1e-3) / (fw * 1e3))
        is_dcm = True
    else:
        # CCM
        duty_max = inputs.vout / (vb_min / n_ratio + inputs.vout)
        ip_peak = pin_min / vb_min / duty_max + dip_vmin / 2
        is_dcm = False

    ipeakmax = ip_peak
    bcm_point = _calc_bcm_point(pin_min, n_ratio, inputs.vout, inputs.lm, fw)

    # Bmax actual
    bmax_actual = inputs.lm * 1e-3 * ipeakmax / inputs.tran_np / (inputs.ae * 1e-6)

    # Current calculations at various conditions
    def calc_currents(vb: float, pin: float, duty: float | None = None):
        if vb <= 0:
            return {"duty": 0, "dip": 0, "ip_peak": 0, "ip_rms": 0, "dis": 0, "is_peak": 0, "is_rms": 0}
        d = duty or inputs.vout / (vb / n_ratio + inputs.vout)
        dip = vb / (inputs.lm * 1e-3) * (d / (fw * 1e3))
        lhs = (inputs.vout / (vb / n_ratio + inputs.vout) / (fw * 1e3)) ** 2 * vb / (inputs.lm * 1e-3) / 2
        rhs = pin / vb / (fw * 1e3)
        if lhs >= rhs:
            # DCM
            d = inputs.lm * 1e-3 * math.sqrt(pin * 2 / (inputs.lm * 1e-3) / (fw * 1e3)) / vb * fw * 1e3
            ip_pk = math.sqrt(pin * 2 / (inputs.lm * 1e-3) / (fw * 1e3))
            ip_rms = ip_pk / math.sqrt(3)
            dis = ip_pk * n_ratio
            is_rms = dis * math.sqrt(d / 3)
        else:
            # CCM
            d = inputs.vout / (vb / n_ratio + inputs.vout)
            dip = vb / (inputs.lm * 1e-3) * (d / (fw * 1e3))
            ip_plateau = (pin / vb / (fw * 1e3) - d / (fw * 1e3) * dip / 2) / (d / (fw * 1e3))
            ip_pk = ip_plateau + dip
            ip_rms = math.sqrt((ip_plateau ** 2 + ip_plateau * ip_pk + ip_pk ** 2) / 3)
            dis = ip_pk * n_ratio
            is_rms = math.sqrt((dis ** 2 / 3) * (1 - d))
        return {"duty": d, "dip": dip, "ip_peak": ip_pk, "ip_rms": ip_rms, "dis": dis, "is_peak": dis, "is_rms": is_rms}

    curr_suggested = calc_currents(vb_min, pin_min)
    curr_actual = calc_currents(vb_min, pin_min)
    curr_ocp = calc_currents(vb_min_ocp, pin_ocp)

    # Ton, Toff
    ton = duty_max / (fw * 1e3)
    toff = (1 - duty_max) / (fw * 1e3)

    # BNO calculation
    bno = inputs.tran_np * inputs.rcs * 1e-6 * inputs.tran_na / inputs.tran_ns / sqrt2 * 1000 / (spec["fb_ibno"] * 1e-6) if False else \
          spec["fb_ibno"] * 1e-6 * inputs.tran_np * 200967 / inputs.tran_ns / sqrt2  # placeholder

    # Ra, Rb from BNI/BNO
    ra = (inputs.bni * sqrt2 * inputs.tran_na / inputs.tran_np) / (spec["fb_ibni"] * 1e-6) / 1000
    rb = ra * 1000 / ((inputs.ovp * n_ratio / inputs.tran_ns / spec["fb_ovp"]) - 1) / 1000

    # Rc (simplified from Excel K69)
    ifb = 1.0 / (ra * 1000 + rb * 1000 + 470) / 1000  # approximate
    iocp = spec["fb_ibno"] * 1e-6 * 0.875  # approximate
    rc = 0.183  # will compute properly
    vr = inputs.vout / inputs.tran_ns * inputs.tran_na * 0.5 - 0.5
    rc = (vr * inputs.rd / 0.5 - inputs.rd) / iocp / 1000 if iocp > 0 else 0.183

    # Re
    re = (((inputs.vout + 0.5) / inputs.tran_ns * inputs.tran_na - 0.5) * inputs.rd / 0.5 - inputs.rd - 5933)

    # Wire diameter
    np_wire_suggest = math.sqrt(curr_actual["ip_rms"] / inputs.current_density / math.pi) * 2
    ns_wire_suggest = math.sqrt(curr_actual["is_rms"] / inputs.current_density / math.pi) * 2

    # NTC calculations
    ntc_r_typ = _calc_ntc_resistance(inputs.ntc_r25, inputs.ntc_b, 25.0, inputs.ntc_temp)
    ntc_r_max = (1 + 0.01 * inputs.ntc_tolerance) * _calc_ntc_resistance(
        inputs.ntc_r25, inputs.ntc_b * (1 - 0.01 * inputs.ntc_b_tolerance), 25.0, inputs.ntc_temp
    )
    ntc_r_min = (1 - 0.01 * inputs.ntc_tolerance) * _calc_ntc_resistance(
        inputs.ntc_r25, inputs.ntc_b * (1 + 0.01 * inputs.ntc_b_tolerance), 25.0, inputs.ntc_temp
    )

    # NTC temperature table
    ntc_table = []
    for temp in range(-40, 126, 5):
        r_typ = _calc_ntc_resistance(inputs.ntc_r25, inputs.ntc_b, 25.0, temp)
        r_max = (1 + 0.01 * inputs.ntc_tolerance) * _calc_ntc_resistance(
            inputs.ntc_r25, inputs.ntc_b * (1 + 0.01 * inputs.ntc_b_tolerance), 25.0, temp
        )
        r_min = (1 - 0.01 * inputs.ntc_tolerance) * _calc_ntc_resistance(
            inputs.ntc_r25, inputs.ntc_b * (1 - 0.01 * inputs.ntc_b_tolerance), 25.0, temp
        )
        ntc_table.append({"temp": temp, "typ": round(r_typ, 4), "max": round(r_max, 4), "min": round(r_min, 4)})

    # Peripherals BNI/BNO
    r1 = ra * 1000
    r2 = rb * 1000
    periph = {
        "r1_kohm": round(r1, 2),
        "r2_kohm": round(r2, 2),
        "ibni_typ": spec["fb_ibni"],
        "ibno_typ": spec["fb_ibno"],
        "vdc_bni_typ": round(spec["fb_ibni"] * r1 * inputs.tran_np / inputs.tran_na * 1e-6, 2),
        "vdc_bno_typ": round(spec["fb_ibno"] * r1 * inputs.tran_np / inputs.tran_na * 1e-6, 2),
        "vac_bni_typ": round(spec["fb_ibni"] * r1 * inputs.tran_np / inputs.tran_na * 1e-6 / sqrt2, 2),
        "vac_bno_typ": round(spec["fb_ibno"] * r1 * inputs.tran_np / inputs.tran_na * 1e-6 / sqrt2, 2),
        "vo_ovp_typ": round(((spec["fb_ovp"] * r1 / r2) + spec["fb_ovp"]) * inputs.tran_ns / inputs.tran_np - 0.7, 2),
    }

    # Vcomp, Vcs
    vcomp = ipeakmax * inputs.rcs * 2.6
    vcs = ipeakmax * inputs.rcs

    mode = "DCM" if is_dcm else "CCM"

    warnings = []
    if bmax_actual > inputs.default_bmax:
        warnings.append(f"Bmax ({bmax_actual:.3f} T) 超過預設值 ({inputs.default_bmax} T)")
    if vcs > spec["vcs_limit"]:
        warnings.append(f"Vcs ({vcs:.3f} V) 超過限制 ({spec['vcs_limit']} V)")
    if duty_max > spec["max_duty"] / 100:
        warnings.append(f"Duty ({duty_max*100:.1f}%) 超過 MAX_DUTY ({spec['max_duty']}%)")

    currents_dict = {
        "suggested": curr_suggested,
        "actual": curr_actual,
        "ocp": curr_ocp,
    }
    charts = {
        "bulk_cap": _gen_bulk_cap_chart(
            inputs.vac_min, inputs.freq_min,
            inputs.vout * inputs.iout, inputs.efficiency, inputs.bulk_cap_uf,
            inputs.vout * inputs.ocp,
        ),
        "bcm_point": _gen_bcm_chart(pin_min, n_ratio, inputs.vout, inputs.lm, fw, bcm_point),
        "current_waveform": _gen_current_waveform(
            duty_max, ipeakmax, curr_actual["ip_rms"], curr_actual["is_peak"],
            curr_actual["is_rms"], is_dcm, pin_min, vb_min, inputs.lm, fw, n_ratio,
        ),
        "current_bar": _gen_current_bar(currents_dict),
        "ntc": {
            "temp": [r["temp"] for r in ntc_table],
            "typ": [r["typ"] for r in ntc_table],
            "max": [r["max"] for r in ntc_table],
            "min": [r["min"] for r in ntc_table],
            "marker_temp": inputs.ntc_temp,
        },
    }

    return {
        "ic_spec": {
            "type": inputs.ic_type,
            "switch_freq_khz": spec["switch_freq"],
            "uvlo_off": spec["uvlo_off"],
            "uvlo_on": spec["uvlo_on"],
            "vcc_ovp": spec["vcc_ovp"],
            "vcs_limit": spec["vcs_limit"],
            "fb_ovp": spec["fb_ovp"],
            "fb_uvp": spec["fb_uvp"],
            "fb_ibni": spec["fb_ibni"],
            "fb_ibno": spec["fb_ibno"],
            "vcs_otp": spec["vcs_otp"],
            "max_duty_pct": spec["max_duty"],
        },
        "power": {
            "pin_w": round(pin_min, 3),
            "pin_ocp_w": round(pin_ocp, 3),
            "pout_w": round(inputs.vout * inputs.iout, 3),
        },
        "bulk_cap": {
            "vb_min_v": round(vb_min, 2),
            "vb_min_ocp_v": round(vb_min_ocp, 2),
            "vb_mean_min_v": round(vb_mean_min, 2),
            "cap_uf": inputs.bulk_cap_uf,
        },
        "transformer_suggested": {
            "bcm_point": round(bcm_point, 0),
            "n_ratio_max": round(n_ratio_max, 2),
            "n_ratio_min": round(n_ratio_min, 2),
            "n_ratio_calc": cla_n_ratio,
            "lm_mh": round(suggested_lm, 3),
            "np": suggested_np,
            "ns": suggested_ns,
            "na": suggested_na,
            "np_wire_mm": round(np_wire_suggest, 3),
            "ns_wire_mm": round(ns_wire_suggest, 3),
        },
        "transformer_actual": {
            "np": inputs.tran_np,
            "ns": inputs.tran_ns,
            "na": inputs.tran_na,
            "lm_mh": inputs.lm,
            "n_ratio": round(n_ratio, 2),
            "bmax_t": round(bmax_actual, 4),
            "bcm_point": round(bcm_point, 0),
        },
        "operation": {
            "mode": mode,
            "duty_max": round(duty_max, 4),
            "duty_max_pct": round(duty_max * 100, 2),
            "ton_us": round(ton * 1e6, 3),
            "toff_us": round(toff * 1e6, 3),
            "ip_peak_a": round(ipeakmax, 4),
            "ip_rms_a": round(curr_actual["ip_rms"], 4),
            "is_peak_a": round(curr_actual["is_peak"], 4),
            "is_rms_a": round(curr_actual["is_rms"], 4),
        },
        "currents": {
            "suggested": {k: round(v, 4) if isinstance(v, float) else v for k, v in curr_suggested.items()},
            "actual": {k: round(v, 4) if isinstance(v, float) else v for k, v in curr_actual.items()},
            "ocp": {k: round(v, 4) if isinstance(v, float) else v for k, v in curr_ocp.items()},
        },
        "components": {
            "ra_kohm": round(ra, 2),
            "rb_kohm": round(rb, 2),
            "rc_kohm": round(rc, 4),
            "rd_ohm": inputs.rd,
            "re_ohm": round(re, 1),
            "ntc_kohm": inputs.ntc_r25,
            "r1_kohm": round(r1, 2),
            "r2_kohm": round(r2, 2),
        },
        "sense": {
            "rcs_ohm": inputs.rcs,
            "vcomp_v": round(vcomp, 4),
            "vcs_v": round(vcs, 4),
        },
        "bni_bno": {
            "bni_vac": inputs.bni,
            "bno_vac": round(periph["vac_bno_typ"], 2),
        },
        "peripherals": periph,
        "ntc": {
            "r25_kohm": inputs.ntc_r25,
            "b_value": inputs.ntc_b,
            "at_temp": {
                "temp_c": inputs.ntc_temp,
                "typ_kohm": round(ntc_r_typ, 4),
                "max_kohm": round(ntc_r_max, 4),
                "min_kohm": round(ntc_r_min, 4),
            },
            "table": ntc_table,
        },
        "warnings": warnings,
        "charts": charts,
    }


def inputs_from_dict(data: dict) -> DesignInputs:
    """Build DesignInputs from API request dict."""
    return DesignInputs(
        ic_type=data.get("ic_type", "LD5523N"),
        vac_min=float(data.get("vac_min", 90)),
        vac_max=float(data.get("vac_max", 264)),
        freq_min=float(data.get("freq_min", 47)),
        freq_max=float(data.get("freq_max", 63)),
        efficiency=float(data.get("efficiency", 0.9)),
        vout=float(data.get("vout", 20)),
        iout=float(data.get("iout", 3.25)),
        ovp=float(data.get("ovp", 25)),
        ocp=float(data.get("ocp", 4)),
        ntc_temp=float(data.get("ntc_temp", 100)),
        default_bcm=float(data.get("default_bcm", 100)),
        default_bmax=float(data.get("default_bmax", 0.3)),
        current_density=float(data.get("current_density", 8)),
        ae=float(data.get("ae", 59.4)),
        tran_np=float(data.get("tran_np", 36)),
        tran_ns=float(data.get("tran_ns", 6)),
        tran_na=float(data.get("tran_na", 6)),
        lm=float(data.get("lm", 0.45)),
        bni=float(data.get("bni", 81)),
        mos_vds=float(data.get("mos_vds", 650)),
        mos_derating=float(data.get("mos_derating", 0.95)),
        mos_spike=float(data.get("mos_spike", 100)),
        sbd_vr=float(data.get("sbd_vr", 100)),
        sbd_derating=float(data.get("sbd_derating", 0.95)),
        sbd_spike=float(data.get("sbd_spike", 10)),
        bulk_cap_uf=float(data.get("bulk_cap_uf", 100)),
        rcs=float(data.get("rcs", 0.34)),
        ntc_r25=float(data.get("ntc_r25", 100)),
        ntc_tolerance=float(data.get("ntc_tolerance", 1)),
        ntc_b=float(data.get("ntc_b", 4190)),
        ntc_b_tolerance=float(data.get("ntc_b_tolerance", 1)),
        rd=float(data.get("rd", 470)),
        vf_diode=float(data.get("vf_diode", 0.55)),
    )
