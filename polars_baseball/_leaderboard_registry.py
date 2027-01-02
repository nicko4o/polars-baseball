from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import polars as pl

from polars_baseball._config import SAVANT_ROOT
from polars_baseball.exceptions import InvalidParameterError
from polars_baseball.gateways.savant import SavantGateway

if TYPE_CHECKING:
    from polars_baseball.client import BaseballClient


@dataclass(frozen=True)
class LeaderboardDef:
    path: str
    params: dict[str, str | None]  # None = fill from kwargs by key name

    def build_params(self, **kwargs: object) -> dict[str, str]:
        result: dict[str, str] = {}
        for k, v in self.params.items():
            if v is None:
                val = kwargs.get(k)
                if val is None:
                    result[k] = ""
                else:
                    result[k] = str(val)
            else:
                result[k] = v
        result["csv"] = "true"
        return result


LEADERBOARDS: dict[str, LeaderboardDef] = {
    "exitvelo_barrels": LeaderboardDef(
        path="/leaderboard/statcast",
        params={"type": None, "year": None, "position": "", "team": "", "min": None},
    ),
    "expected_stats": LeaderboardDef(
        path="/leaderboard/expected_statistics",
        params={"type": None, "year": None, "position": "", "team": "", "filterType": "pa", "min": None},
    ),
    "pitch_arsenal_stats": LeaderboardDef(
        path="/leaderboard/pitch-arsenal-stats",
        params={"type": None, "pitchType": "", "year": None, "team": "", "min": None},
    ),
    "bat_tracking": LeaderboardDef(
        path="/leaderboard/bat-tracking/swing-path-attack-angle",
        params={
            "dateStart": None,
            "dateEnd": None,
            "gameType": "Regular",
            "minSwings": None,
            "minGroupSwings": "1",
            "seasonStart": None,
            "seasonEnd": None,
            "type": None,
        },
    ),
    "bat_tracking_summary": LeaderboardDef(
        path="/leaderboard/bat-tracking",
        params={
            "dateStart": None,
            "dateEnd": None,
            "gameType": "Regular",
            "minSwings": None,
            "minGroupSwings": "1",
            "seasonStart": None,
            "seasonEnd": None,
            "type": None,
        },
    ),
    "run_value": LeaderboardDef(
        path="/leaderboard/swing-take",
        params={
            "year": None,
            "team": "",
            "leverage": "Neutral",
            "group": None,
            "type": "All",
            "sub_type": "null",
            "min": "q",
        },
    ),
    "sprint_speed": LeaderboardDef(
        path="/leaderboard/sprint_speed",
        params={"year": None, "position": "", "team": "", "min": None},
    ),
    "running_splits": LeaderboardDef(
        path="/running_splits",
        params={"type": None, "bats": "", "year": None, "position": "", "team": "", "min": None},
    ),
    "base_stealing": LeaderboardDef(
        path="/leaderboard/basestealing-run-value",
        params={"year": None, "min": None},
    ),
    "fielding_run_value": LeaderboardDef(
        path="/leaderboard/fielding-run-value",
        params={
            "gameType": "Regular",
            "seasonStart": None,
            "seasonEnd": None,
            "type": "fielder",
            "position": None,
            "minInnings": None,
            "minResults": "1",
        },
    ),
    "directional_oaa": LeaderboardDef(
        path="/directional_outs_above_average",
        params={"year": None, "min": None, "team": ""},
    ),
    "catch_probability": LeaderboardDef(
        path="/leaderboard/catch_probability",
        params={"type": "player", "min": None, "year": None, "total": ""},
    ),
    "outfielder_jump": LeaderboardDef(
        path="/leaderboard/outfield_jump",
        params={"year": None, "min": None},
    ),
    "poptime": LeaderboardDef(
        path="/leaderboard/poptime",
        params={"year": None, "team": "", "min2b": None, "min3b": None},
    ),
    "catcher_framing": LeaderboardDef(
        path="/leaderboard/catcher-framing",
        params={
            "type": "catcher",
            "seasonStart": None,
            "seasonEnd": None,
            "team": "",
            "min": None,
            "sortColumn": "rv_tot",
            "sortDirection": "desc",
        },
    ),
    "catcher_blocking": LeaderboardDef(
        path="/leaderboard/catcher-blocking",
        params={"year": None, "min_chances": None},
    ),
    "pitch_tempo": LeaderboardDef(
        path="/leaderboard/pitch-tempo",
        params={"season_start": None, "season_end": None, "n": None},
    ),
    "arm_strength": LeaderboardDef(
        path="/leaderboard/arm-strength",
        params={"type": "player", "year": None, "position": "", "team": "", "min": None},
    ),
    "baserunning_run_value": LeaderboardDef(
        path="/leaderboard/baserunning-run-value",
        params={"year": None, "min": None},
    ),
    "catcher_throwing": LeaderboardDef(
        path="/leaderboard/catcher-throwing",
        params={"year": None, "min_att": None},
    ),
    "catcher_stance": LeaderboardDef(
        path="/leaderboard/catcher-stance",
        params={"year": None},
    ),
    "outs_above_average": LeaderboardDef(
        path="/leaderboard/outs_above_average",
        params={
            "type": None,
            "startYear": None,
            "endYear": None,
            "split": "no",
            "team": "",
            "range": "year",
            "min": None,
            "pos": None,
            "roles": "",
            "viz": "hide",
        },
    ),
}


async def fetch_leaderboard(name: str, client: BaseballClient, **kwargs: object) -> pl.DataFrame:
    reg = LEADERBOARDS.get(name)
    if reg is None:
        raise InvalidParameterError(f"Unknown leaderboard: {name}")
    url = f"{SAVANT_ROOT}{reg.path}"
    params = reg.build_params(**kwargs)
    savant_client = getattr(client, "savant", None)
    active_gateway = getattr(savant_client, "_gateway", None)
    if not isinstance(active_gateway, SavantGateway):
        active_gateway = SavantGateway(client)
    return await active_gateway.get_leaderboard(url, params)
