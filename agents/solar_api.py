"""PVGIS REST API + astronomical sun-angle & climate/thermal loss calculator."""

from __future__ import annotations

import requests

from agents.state import SolarData

PVGIS_PVCALC_URL = "https://re.jrc.ec.europa.eu/api/v5_2/PVcalc"

_MONTHLY_WEIGHTS = [
    0.048,  # Jan
    0.056,  # Feb
    0.078,  # Mar
    0.091,  # Apr
    0.107,  # May
    0.118,  # Jun
    0.125,  # Jul
    0.117,  # Aug
    0.097,  # Sep
    0.074,  # Oct
    0.050,  # Nov
    0.039,  # Dec
]


def _compute_sun_angles(latitude: float) -> tuple[float, float, float, float]:
    """Return (summer_noon_deg, equinox_noon_deg, winter_noon_deg, optimal_tilt_deg)."""
    lat_abs = min(66.0, max(0.0, abs(latitude)))
    equinox_noon = round(90.0 - lat_abs, 1)
    summer_noon = round(min(90.0, 90.0 - abs(lat_abs - 23.44)), 1)
    winter_noon = round(max(4.0, 90.0 - lat_abs - 23.44), 1)
    # Empirical PVGIS optimal fixed-tilt approximation across Mediterranean/Europe
    opt_tilt = round(max(15.0, min(40.0, 3.7 + 0.69 * lat_abs)), 1)
    return summer_noon, equinox_noon, winter_noon, opt_tilt


def _fetch_ambient_temp_c(latitude: float, longitude: float) -> float:
    """Query Open-Meteo archive/forecast mean temperature if online, else latitude model."""
    try:
        resp = requests.get(
            "https://climate-api.open-meteo.com/v1/climate",
            params={
                "latitude": round(latitude, 3),
                "longitude": round(longitude, 3),
                "start_date": "2020-01-01",
                "end_date": "2020-12-31",
                "models": "EC_Earth3P_HR",
                "daily": "temperature_2m_mean",
            },
            timeout=2.5,
        )
        if resp.ok:
            vals = resp.json().get("daily", {}).get("temperature_2m_mean") or []
            clean = [float(v) for v in vals if v is not None]
            if clean:
                return round(sum(clean) / len(clean), 1)
    except Exception:
        pass
    # Deterministic Turkish/regional latitude + continentality estimate
    return round(max(6.0, min(24.0, 39.5 - 0.66 * abs(latitude))), 1)


def _build_climate_note(
    latitude: float,
    irradiation_y: float,
    temp_loss: float,
    avg_temp_c: float,
    summer_ang: float,
    winter_ang: float,
    opt_tilt: float,
) -> str:
    return (
        f"{abs(latitude):.2f}° Kuzey enleminde güneş öğle vakti yazın {summer_ang}°, kışın {winter_ang}° açıyla gelir "
        f"(yıllık optimum panel eğimi: {opt_tilt}°). Bölge yılda {irradiation_y:,.0f} kWh/m² güneş ışınımı alır; "
        f"ortalama {avg_temp_c}°C hava sıcaklığı nedeniyle panellerde %{abs(temp_loss):.1f} ısıl verim kaybı oluşur."
    )


def get_demo_solar_data(
    latitude: float,
    longitude: float,
    tilt_deg: float = 15.0,
) -> SolarData:
    """Return realistic latitude-dependent fallback solar yield, sun angles & thermal loss."""
    lat_abs = abs(latitude)
    summer_ang, equinox_ang, winter_ang, opt_tilt = _compute_sun_angles(latitude)

    base_irradiation = max(1250.0, min(2180.0, 2920.0 - 26.0 * lat_abs))
    tilt_penalty_factor = max(0.88, 1.0 - abs(tilt_deg - opt_tilt) * 0.0022)
    annual_irrad = round(base_irradiation * tilt_penalty_factor, 1)
    daily_irrad = round(annual_irrad / 365.0, 2)

    avg_temp = round(max(6.0, min(24.0, 39.5 - 0.66 * lat_abs)), 1)
    temp_loss = round(-(4.2 + max(0.0, avg_temp - 8.0) * 0.48), 2)
    angle_loss = -2.85
    total_loss = round(-14.0 + temp_loss + angle_loss, 2)

    annual_kwh_per_kwp = round(annual_irrad * (1.0 + total_loss / 100.0), 2)
    monthly = [round(annual_kwh_per_kwp * w, 2) for w in _MONTHLY_WEIGHTS]

    note = _build_climate_note(
        latitude, annual_irrad, temp_loss, avg_temp, summer_ang, winter_ang, opt_tilt
    )

    return SolarData(
        latitude=latitude,
        longitude=longitude,
        annual_kwh_per_kwp=annual_kwh_per_kwp,
        annual_irradiation_kwh_m2=annual_irrad,
        daily_irradiation_kwh_m2=daily_irrad,
        temp_loss_percent=temp_loss,
        angle_loss_percent=angle_loss,
        total_loss_percent=total_loss,
        avg_ambient_temp_c=avg_temp,
        summer_noon_angle_deg=summer_ang,
        equinox_noon_angle_deg=equinox_ang,
        winter_noon_angle_deg=winter_ang,
        monthly_kwh_per_kwp=monthly,
        optimal_tilt_deg=opt_tilt,
        climate_note=note,
        source="demo_fallback",
    )


def fetch_solar_data(
    latitude: float,
    longitude: float,
    tilt_deg: float = 15.0,
    azimuth_deg: float = 0.0,
    timeout_sec: float = 10.0,
) -> SolarData:
    """Query PVGIS v5.2 PVcalc API for irradiation, thermal loss & yield; fallback safely."""
    params = {
        "lat": latitude,
        "lon": longitude,
        "peakpower": 1,
        "loss": 14,
        "angle": tilt_deg,
        "aspect": azimuth_deg,
        "outputformat": "json",
    }

    try:
        resp = requests.get(PVGIS_PVCALC_URL, params=params, timeout=timeout_sec)
        resp.raise_for_status()
        payload = resp.json()

        outputs = payload["outputs"]
        fixed_tot = outputs["totals"]["fixed"]
        annual_ey = float(fixed_tot["E_y"])
        annual_hi = float(fixed_tot.get("H(i)_y", annual_ey * 1.26))
        daily_hi = float(fixed_tot.get("H(i)_d", annual_hi / 365.0))
        temp_loss = float(fixed_tot.get("l_tg", -7.5))
        angle_loss = float(fixed_tot.get("l_aoi", -2.8))
        total_loss = float(fixed_tot.get("l_total", -22.0))
        monthly_list = [float(m["E_m"]) for m in outputs["monthly"]["fixed"]]

        if annual_ey <= 0 or len(monthly_list) != 12:
            raise ValueError("Unexpected PVGIS response structure")

        summer_ang, equinox_ang, winter_ang, opt_tilt = _compute_sun_angles(latitude)
        avg_temp = _fetch_ambient_temp_c(latitude, longitude)
        note = _build_climate_note(
            latitude, annual_hi, temp_loss, avg_temp, summer_ang, winter_ang, opt_tilt
        )

        return SolarData(
            latitude=latitude,
            longitude=longitude,
            annual_kwh_per_kwp=round(annual_ey, 2),
            annual_irradiation_kwh_m2=round(annual_hi, 1),
            daily_irradiation_kwh_m2=round(daily_hi, 2),
            temp_loss_percent=round(temp_loss, 2),
            angle_loss_percent=round(angle_loss, 2),
            total_loss_percent=round(total_loss, 2),
            avg_ambient_temp_c=avg_temp,
            summer_noon_angle_deg=summer_ang,
            equinox_noon_angle_deg=equinox_ang,
            winter_noon_angle_deg=winter_ang,
            monthly_kwh_per_kwp=[round(v, 2) for v in monthly_list],
            optimal_tilt_deg=opt_tilt,
            climate_note=note,
            source="pvgis_api",
        )
    except Exception:
        return get_demo_solar_data(latitude=latitude, longitude=longitude, tilt_deg=tilt_deg)
