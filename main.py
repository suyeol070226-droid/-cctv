
import os
import asyncio
import aiohttp
import discord

from dotenv import load_dotenv

# =====================================
# 1. 환경변수 설정
# =====================================

load_dotenv()

STEAM_API_KEY = os.getenv("STEAM_API_KEY")
STEAM_ID = os.getenv("STEAM_ID")
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
CHANNEL_ID = os.getenv("DISCORD_CHANNEL_ID")

POLL_INTERVAL = 60

RUN_DURATION = int(
    os.getenv("RUN_DURATION_SECONDS", "10800")
)

# =====================================
# 2. Discord 봇 설정
# =====================================

intents = discord.Intents.default()

bot = discord.Client(intents=intents)

previous_game = None
initialized = False
monitor_task = None
connection_notified = False


# =====================================
# 3. Steam 게임 정보 가져오기
# =====================================

async def get_game(session):

    url = (
        "https://api.steampowered.com/"
        "ISteamUser/GetPlayerSummaries/v2/"
    )

    params = {
        "key": STEAM_API_KEY,
        "steamids": STEAM_ID
    }

    async with session.get(
        url,
        params=params,
        timeout=15
    ) as response:

        response.raise_for_status()
        data = await response.json()

    players = data.get("response", {}).get("players", [])

    if not players:
        raise RuntimeError(
            "Steam 플레이어 정보를 가져오지 못했습니다. "
            "Steam ID와 API 키 및 프로필 공개 설정을 확인하세요."
        )

    player = players[0]

    print("-------------------------------------")
    print("Steam 닉네임:", player.get("personaname"))
    print("Steam 상태:", player.get("personastate"))
    print("게임 정보:", player.get("gameextrainfo"))
    print("-------------------------------------")

    return player.get("gameextrainfo")


# =====================================
# 4. Discord 메시지 보내기
# =====================================

async def notify(title, description, color):

    channel = bot.get_channel(int(CHANNEL_ID))

    if channel is None:
        channel = await bot.fetch_channel(int(CHANNEL_ID))

    embed = discord.Embed(
        title=title,
        description=description,
        color=color
    )

    embed.set_footer(
        text="Steam Game Notifier"
    )

    await channel.send(embed=embed)

    print("Discord 알림 전송 성공:", title)


# =====================================
# 5. Steam 게임 상태 감시
# =====================================

async def monitor():

    global previous_game
    global initialized

    loop = asyncio.get_running_loop()

    start_time = loop.time()

    timeout = aiohttp.ClientTimeout(total=20)

    print("=====================================")
    print("Steam 게임 감시 시작!")
    print("감시 시간:", RUN_DURATION, "초")
    print("=====================================")

    async with aiohttp.ClientSession(
        timeout=timeout
    ) as session:

        while not bot.is_closed():

            elapsed = loop.time() - start_time
            remaining = RUN_DURATION - elapsed

            if remaining <= 0:
                break

            try:

                current_game = await get_game(session)

                print(
                    "[Steam 확인] 현재 게임:",
                    current_game
                )

                # 최초 실행
                if not initialized:

                    previous_game = current_game
                    initialized = True

                    if current_game:

                        await notify(
                            "🎮 현재 플레이 중인 게임",
                            f"친구가 현재 **{current_game}** 게임을 플레이하고 있습니다!",
                            discord.Color.green()
                        )

                    else:

                        print("현재 플레이 중인 게임 없음")

                # 게임 시작
                elif (
                    previous_game is None
                    and current_game is not None
                ):

                    await notify(
                        "🎮 게임 시작!",
                        f"친구가 **{current_game}** 게임을 시작했습니다!",
                        discord.Color.green()
                    )

                    print("게임 시작:", current_game)

                # 게임 종료
                elif (
                    previous_game is not None
                    and current_game is None
                ):

                    await notify(
                        "🛑 게임 종료!",
                        f"친구가 **{previous_game}** 게임을 종료했습니다.",
                        discord.Color.red()
                    )

                    print("게임 종료:", previous_game)

                # 게임 변경
                elif (
                    previous_game is not None
                    and current_game is not None
                    and previous_game != current_game
                ):

                    await notify(
                        "🔄 게임 변경!",
                        f"**{previous_game}** → **{current_game}**",
                        discord.Color.blue()
                    )

                    print(
                        "게임 변경:",
                        previous_game,
                        "->",
                        current_game
                    )

                previous_game = current_game

            except asyncio.CancelledError:
                raise

            except Exception as error:

                print(
                    "Steam 조회 오류:",
                    repr(error)
                )

            # 남은 시간보다 길게 대기하지 않음
            elapsed = loop.time() - start_time
            remaining = RUN_DURATION - elapsed

            if remaining > 0:
                await asyncio.sleep(
                    min(POLL_INTERVAL, remaining)
                )

    print("=====================================")
    print("Steam 게임 감시 종료")
    print("=====================================")

    await bot.close()


# =====================================
# 6. Discord 봇 접속
# =====================================

@bot.event
async def on_ready():

    global monitor_task
    global connection_notified

    print("=====================================")
    print("Discord 봇 접속 성공!")
    print("봇 이름:", bot.user)
    print("=====================================")

    # 연결 테스트 메시지 중복 방지
    if not connection_notified:

        try:

            await notify(
                "✅ 봇 연결 테스트 성공!",
                "Steam Game Notifier가 정상적으로 연결되었습니다.",
                discord.Color.green()
            )

            connection_notified = True

        except Exception as error:

            print(
                "Discord 메시지 전송 실패:",
                repr(error)
            )

    # 감시 작업 중복 실행 방지
    if monitor_task is None or monitor_task.done():

        monitor_task = asyncio.create_task(
            monitor()
        )


# =====================================
# 7. 설정 확인
# =====================================

if not all([
    STEAM_API_KEY,
    STEAM_ID,
    DISCORD_TOKEN,
    CHANNEL_ID
]):

    raise RuntimeError(
        "환경변수 또는 GitHub Secrets 설정을 확인하세요."
    )

try:

    int(CHANNEL_ID)

except ValueError:

    raise RuntimeError(
        "DISCORD_CHANNEL_ID는 숫자여야 합니다."
    )


# =====================================
# 8. 봇 실행
# =====================================

print("Steam Game Notifier 시작!")

bot.run(DISCORD_TOKEN)
