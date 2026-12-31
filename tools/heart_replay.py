"""从香港公开路线生成模拟 FIT，仅供断网模拟器测试，禁止上传为真实活动。"""
from pathlib import Path

from tools.pace_gpx import generate


def pulse(second):
    """合成三角波，每秒变化 1 bpm，每 120 秒一个周期。"""
    return 160-abs(second%120-60)


def write_fixture(points,dest,*,distances=None):
    from fit_tool.fit_file_builder import FitFileBuilder
    from fit_tool.profile.messages.file_id_message import FileIdMessage
    from fit_tool.profile.messages.event_message import EventMessage
    from fit_tool.profile.messages.record_message import RecordMessage
    from fit_tool.profile.messages.lap_message import LapMessage
    from fit_tool.profile.messages.session_message import SessionMessage
    from fit_tool.profile.messages.activity_message import ActivityMessage
    from fit_tool.profile.profile_type import Event, EventType, FileType, Manufacturer, Sport, LapTrigger

    if distances is None and len(points)!=401:
        raise ValueError('需要 401 个连续位置')
    start = 1735689600000
    duration = len(points)-1
    if distances is not None and (len(distances)!=len(points) or duration<1 or distances[0]!=0
                                  or any(b<a for a,b in zip(distances,distances[1:]))):
        raise ValueError('合成里程须逐点对应、从零起且不倒退')
    end = start+duration*1000
    builder = FitFileBuilder()
    identity = FileIdMessage()
    identity.type = FileType.ACTIVITY
    identity.manufacturer = Manufacturer.DEVELOPMENT.value
    identity.product = 0
    identity.time_created = start
    builder.add(identity)

    def timer(stamp,kind):
        event = EventMessage()
        event.event = Event.TIMER
        event.event_type = kind
        event.timestamp = stamp
        builder.add(event)

    timer(start,EventType.START)
    for i,(lon,lat,alt) in enumerate(points):
        point = RecordMessage()
        point.timestamp = start+1000*i
        point.position_lat = float(lat)
        point.position_long = float(lon)
        point.altitude = float(alt)
        if distances is None:
            point.speed = 5
        point.distance = i*5 if distances is None else distances[i]
        point.heart_rate = pulse(i)
        point.cadence = 80+(i//20)%10
        builder.add(point)
    timer(end,EventType.STOP_ALL)
    lap = LapMessage()
    lap.lap_trigger = LapTrigger.SESSION_END
    session = SessionMessage()
    session.sport = Sport.RUNNING
    session.first_lap_index = 0
    session.num_laps = 1
    for message,kind in [(lap,Event.LAP),(session,Event.SESSION)]:
        message.timestamp = end
        message.start_time = start
        message.event = kind
        message.event_type = EventType.STOP
        message.total_distance = 2000 if distances is None else distances[-1]
        message.total_elapsed_time = duration
        message.total_timer_time = duration
        builder.add(message)
    activity = ActivityMessage()
    activity.timestamp = end
    activity.event = Event.ACTIVITY
    activity.event_type = EventType.STOP
    activity.total_timer_time = duration
    activity.num_sessions = 1
    builder.add(activity)
    builder.build().to_file(str(dest))


if __name__=='__main__':
    folder = Path('build/hk')
    write_fixture(generate(folder,mile=True),folder/'synthetic-heart.fit')
