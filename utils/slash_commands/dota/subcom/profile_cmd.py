import aiohttp
import disnake

from utils.opendota_cache import cached
from utils.storage import get_user_steam_id
from utils.config import STRATZ_API_KEY
from utils.slash_commands.dota.helpers import format_rank_tier, ProfileLinksView, update_member_dota_role

async def get_stratz_rank(account_id: int) -> int | None:
    if not STRATZ_API_KEY:
        return None
        
    url = "https://api.stratz.com/graphql"
    headers = {
        "Authorization": f"Bearer {STRATZ_API_KEY}",
        "Content-Type": "application/json"
    }
    query = f"query {{ player(steamAccountId: {account_id}) {{ steamAccount {{ seasonRank }} }} }}"
    
    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(url, json={"query": query}, headers=headers, timeout=3) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    player = data.get("data", {}).get("player")
                    if player and player.get("steamAccount"):
                        return player["steamAccount"].get("seasonRank")
        except Exception:
            pass
    return None

async def handle_profile(inter: disnake.ApplicationCommandInteraction, steam_id: int | None):
    account_id = steam_id if steam_id else get_user_steam_id(inter.author.id)

    if not account_id:
        await inter.response.send_message("❌ **No linked account found!**\nUse `/dota connect` first, or pass a Steam ID.", ephemeral=True)
        return

    await inter.response.defer()

    base_url = f"https://api.opendota.com/api/players/{account_id}"

    # 1. Дані OpenDota беремо з кешу (оновлюються раз на добу), а не при кожному запуску команди
    async def fetch():
        async with aiohttp.ClientSession(headers={"User-Agent": "Mozilla/5.0"}) as session:
            async with session.get(base_url, timeout=10) as r1, \
                       session.get(f"{base_url}/wl", timeout=10) as r2, \
                       session.get(f"{base_url}/recentMatches", timeout=10) as r3:
                if r1.status != 200:
                    return None
                return {"player": await r1.json(),
                        "wl": await r2.json() if r2.status == 200 else {"win": 0, "lose": 0},
                        "recent": await r3.json() if r3.status == 200 else []}

    try:
        bundle = await cached(f"profile:{account_id}", fetch)
    except Exception as e:
        print(f"Error fetching Dota profile: {e}")
        await inter.edit_original_response(content="❌ Error connecting to OpenDota API.")
        return
    if not bundle:
        await inter.edit_original_response(content="❌ Failed to fetch player profile. Check if your profile is public.")
        return
    player_data, wl_data, recent_matches = bundle["player"], bundle["wl"], bundle["recent"]

    # 2. Получаем актуальный ранг со Stratz
    stratz_rank = await cached(f"stratz_rank:{account_id}", lambda: get_stratz_rank(account_id))
    
    # Если Stratz нашел ранг - берем его. Если нет - берем старый с OpenDota
    rank_tier = stratz_rank if stratz_rank else player_data.get("rank_tier")

    profile_info = player_data.get("profile") or {}
    player_name = profile_info.get("personaname", "Unknown Player")
    avatar_url = profile_info.get("avatarfull")
    loc_country = profile_info.get("loccountrycode") or "🌍"
    rank_str = format_rank_tier(rank_tier)

    wins = wl_data.get("win", 0)
    losses = wl_data.get("lose", 0)
    total_matches = wins + losses
    winrate = (wins / total_matches * 100) if total_matches > 0 else 0.0

    embed = disnake.Embed(
        title=f"📊 Dota 2 Profile — {player_name} [{loc_country}]",
        description=f"**Friend ID:** `{account_id}`\n**Current Rank:** `{rank_str}`",
        color=disnake.Color.blue()
    )
    if avatar_url:
        embed.set_thumbnail(url=avatar_url)

    embed.add_field(
        name="📈 Winrate & Matches",
        value=(
            f"• **Total:** `{total_matches}` matches\n"
            f"• **Wins:** `{wins}` | **Losses:** `{losses}`\n"
            f"• **Winrate:** `{winrate:.1f}%`"
        ),
        inline=True
    )

    if recent_matches and isinstance(recent_matches, list):
        match_lines = []
        for m in recent_matches[:5]:
            is_radiant = m.get("player_slot", 0) < 128
            radiant_win = m.get("radiant_win", False)
            won = (is_radiant and radiant_win) or (not is_radiant and not radiant_win)
            outcome_icon = "🟢 **WIN**" if won else "🔴 **LOSS**"
            duration_min = m.get("duration", 0) // 60
            match_lines.append(
                f"{outcome_icon} • `{m.get('kills', 0)}/{m.get('deaths', 0)}/{m.get('assists', 0)}` • ⏱️ `{duration_min}m`"
            )
        embed.add_field(name="🕒 Recent Matches (Last 5)", value="\n".join(match_lines), inline=False)
    else:
        embed.add_field(name="🕒 Recent Matches", value="*No recent public matches found.*", inline=False)

    embed.set_footer(text=f"Requested by {inter.author.display_name}", icon_url=inter.author.display_avatar.url)

    if inter.guild:
        await update_member_dota_role(inter.author, rank_tier)

    view = ProfileLinksView(account_id)
    await inter.edit_original_response(content=None, embed=embed, view=view)