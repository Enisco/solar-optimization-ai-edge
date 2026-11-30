"""Hourly weather from NASA POWER and the PV output model.

Run:  python -m src.weather      (downloads and caches all sites and years, prints a summary)

- download_year(): one year for one site, cached as JSON in data/raw/nasa_power/.
- load_weather(): all years for one site, in Africa/Lagos local time.
- pv_output_kw(): PVWatts-style AC output for a PV array (pvlib).
- clearsky_pv_kw(): the same model under clear-sky irradiance (used later as a forecast feature).

Time convention: every row is labelled with the START of its hour, in local time
(Africa/Lagos, UTC+1). NASA POWER values are hour averages, so the sun position is
computed at the middle of the hour.
"""

import json

import pandas as pd
import pvlib
import requests

from src import config

HALF_HOUR = pd.Timedelta(minutes=30)


def cache_path(site_key, year):
    return config.WEATHER_CACHE_DIR / f"{site_key}_{year}.json"


def download_year(site_key, year):
    """Download one year of hourly data (UTC) for a site, unless it is already cached."""
    path = cache_path(site_key, year)
    if path.exists():
        return json.loads(path.read_text())
    site = config.SITES[site_key]
    params = {
        "parameters": ",".join(config.NASA_POWER["parameters"]),
        "community": config.NASA_POWER["community"],
        "latitude": site["lat"],
        "longitude": site["lon"],
        # Ask for one day either side so the year is complete after the UTC -> local shift.
        "start": f"{year - 1}1231",
        "end": f"{year + 1}0101",
        "format": "JSON",
        "time-standard": "UTC",
    }
    print(f"  downloading NASA POWER {site_key} {year} ...")
    response = requests.get(config.NASA_POWER["url"], params=params, timeout=300)
    response.raise_for_status()
    data = response.json()
    config.WEATHER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return data


def to_frame(data):
    """NASA POWER JSON -> DataFrame with a UTC hourly index and readable column names."""
    p = data["properties"]["parameter"]
    df = pd.DataFrame(p)
    df.index = pd.to_datetime(df.index, format="%Y%m%d%H", utc=True)
    df = df.replace(config.NASA_POWER["fill_value"], float("nan"))
    return df.rename(
        columns={
            "ALLSKY_SFC_SW_DWN": "ghi",
            "ALLSKY_SFC_SW_DNI": "dni",
            "ALLSKY_SFC_SW_DIFF": "dhi",
            "T2M": "temp_air",
            "WS10M": "wind_speed",
        }
    )


def load_weather(site_key, years=None):
    """All requested years for one site, hourly, local time, gaps filled."""
    years = years or config.YEARS
    frames = [to_frame(download_year(site_key, y)) for y in years]
    df = pd.concat(frames)
    df = df[~df.index.duplicated(keep="first")].sort_index()
    df.index = df.index.tz_convert(config.TIMEZONE)
    local = pd.date_range(
        f"{years[0]}-01-01", f"{years[-1]}-12-31 23:00", freq="h", tz=config.TIMEZONE
    )
    df = df.reindex(local)
    n_missing = int(df.isna().any(axis=1).sum())
    if n_missing:
        print(f"  {site_key}: filling {n_missing} missing hours by interpolation")
        df = df.interpolate(limit_direction="both")
    df[["ghi", "dni", "dhi"]] = df[["ghi", "dni", "dhi"]].clip(lower=0)
    return df


def _location(site_key):
    site = config.SITES[site_key]
    return pvlib.location.Location(site["lat"], site["lon"], tz=config.TIMEZONE)


def _ac_power_kw(index, ghi, dni, dhi, temp_air, wind_speed, site_key, kwp):
    """PVWatts chain: plane-of-array irradiance -> cell temperature -> DC -> losses -> AC."""
    mid = index + HALF_HOUR
    sun = _location(site_key).get_solarposition(mid)
    poa = pvlib.irradiance.get_total_irradiance(
        surface_tilt=config.PV["tilt_deg"],
        surface_azimuth=config.PV["azimuth_deg"],
        solar_zenith=sun["apparent_zenith"].values,
        solar_azimuth=sun["azimuth"].values,
        dni=dni,
        ghi=ghi,
        dhi=dhi,
        dni_extra=pvlib.irradiance.get_extra_radiation(mid).values,
        model="haydavies",
        albedo=config.PV["albedo"],
    )
    poa_global = pd.Series(poa["poa_global"], index=index).fillna(0).clip(lower=0)
    temp_cell = pvlib.temperature.faiman(
        poa_global, temp_air, wind_speed, u0=config.PV["faiman_u0"], u1=config.PV["faiman_u1"]
    )
    pdc0 = kwp * 1000.0
    pdc = pvlib.pvsystem.pvwatts_dc(poa_global, temp_cell, pdc0, config.PV["gamma_pdc_per_c"])
    pdc = pdc * (1 - config.PV["system_losses_pct"] / 100)
    pac = pvlib.inverter.pvwatts(pdc, pdc0, eta_inv_nom=config.PV["inverter_eta_nom"])
    return (pd.Series(pac, index=index).clip(lower=0) / 1000.0).fillna(0)


def pv_output_kw(weather, site_key, kwp=None):
    """Actual PV AC output (kW, hour average) for the weather in `weather`."""
    kwp = config.PV["kwp"] if kwp is None else kwp
    return _ac_power_kw(
        weather.index,
        weather["ghi"],
        weather["dni"],
        weather["dhi"],
        weather["temp_air"],
        weather["wind_speed"],
        site_key,
        kwp,
    )


def clearsky_pv_kw(index, site_key, temp_air, wind_speed, kwp=None):
    """PV output under clear-sky irradiance (Ineichen model with pvlib's Linke turbidity)."""
    kwp = config.PV["kwp"] if kwp is None else kwp
    cs = _location(site_key).get_clearsky(index + HALF_HOUR)
    cs.index = index
    return _ac_power_kw(index, cs["ghi"], cs["dni"], cs["dhi"], temp_air, wind_speed, site_key, kwp)


def main():
    for site_key in config.SITES:
        w = load_weather(site_key)
        pv = pv_output_kw(w, site_key, kwp=1.0)
        yearly = pv.groupby(pv.index.year).sum()
        print(
            f"{site_key}: PV kWh/kWp per year: "
            + ", ".join(f"{y} {v:.0f}" for y, v in yearly.items())
            + f" | mean temp {w['temp_air'].mean():.1f} C"
        )


if __name__ == "__main__":
    main()
