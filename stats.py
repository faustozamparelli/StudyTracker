import sqlite3
from datetime import datetime, timedelta
from collections import defaultdict
import sys

def connect_db(db_path='study_log.db'):
    """Connect to the SQLite database."""
    return sqlite3.connect(db_path)

def parse_datetime(dt_str):
    """Parse datetime string to datetime object."""
    if not dt_str or dt_str == '<null>':
        return None
    # Handle different datetime formats
    try:
        # Try with microseconds
        return datetime.fromisoformat(dt_str.replace(' ', 'T'))
    except:
        try:
            # Try without microseconds
            return datetime.strptime(dt_str, '%Y-%m-%dT%H:%M:%S')
        except:
            # Try date only format
            return datetime.strptime(dt_str, '%Y-%m-%d')

def get_study_data(conn):
    """Fetch study sessions and pauses from database."""
    cursor = conn.cursor()
    
    # Get study sessions
    cursor.execute("SELECT session_id, session_date, start_time, end_time, topic FROM study_sessions")
    sessions = cursor.fetchall()
    
    # Get pauses
    cursor.execute("SELECT pause_id, session_id, pause_start, pause_end FROM study_pauses ORDER BY pause_start")
    pauses = cursor.fetchall()
    
    return sessions, pauses

def split_time_by_day(start_dt, end_dt):
    """Split a time period into daily chunks."""
    if start_dt is None or end_dt is None:
        return []
    
    chunks = []
    current = start_dt
    
    while current < end_dt:
        # End of current day at midnight
        day_end = datetime.combine(current.date() + timedelta(days=1), datetime.min.time())
        
        # If the period ends before midnight, use the actual end time
        if end_dt < day_end:
            chunks.append((current.date(), current, end_dt))
            break
        else:
            chunks.append((current.date(), current, day_end))
            current = day_end
    
    return chunks

def calculate_daily_study_times(sessions, pauses):
    """Calculate actual study time per day, properly handling multi-day sessions."""
    
    # Organize pauses by session_id
    pauses_by_session = defaultdict(list)
    for pause_id, session_id, pause_start, pause_end in pauses:
        pause_start_dt = parse_datetime(pause_start)
        pause_end_dt = parse_datetime(pause_end)
        if pause_start_dt and pause_end_dt:
            pauses_by_session[session_id].append((pause_start_dt, pause_end_dt))
    
    # Sort pauses for each session
    for session_id in pauses_by_session:
        pauses_by_session[session_id].sort(key=lambda x: x[0])
    
    daily_times = defaultdict(float)
    daily_topics = defaultdict(set)
    
    for session in sessions:
        session_id, session_date, start_str, end_str, topic = session
        
        start_time = parse_datetime(start_str)
        end_time = parse_datetime(end_str)
        
        # If session is ongoing, use current time
        if end_time is None:
            end_time = datetime.now()
        
        # Get pauses for this session
        session_pauses = pauses_by_session.get(session_id, [])
        
        # Build active study periods (between pauses)
        study_periods = []
        
        if not session_pauses:
            # No pauses, entire session is active
            study_periods.append((start_time, end_time))
        else:
            # Add study time before first pause
            if start_time < session_pauses[0][0]:
                study_periods.append((start_time, session_pauses[0][0]))
            
            # Add study time between pauses
            for i in range(len(session_pauses) - 1):
                pause_end = session_pauses[i][1]
                next_pause_start = session_pauses[i + 1][0]
                if pause_end < next_pause_start:
                    study_periods.append((pause_end, next_pause_start))
            
            # Add study time after last pause
            last_pause_end = session_pauses[-1][1]
            if last_pause_end < end_time:
                study_periods.append((last_pause_end, end_time))
        
        # Now split each study period by day and attribute time to correct days
        for period_start, period_end in study_periods:
            daily_chunks = split_time_by_day(period_start, period_end)
            for date, chunk_start, chunk_end in daily_chunks:
                duration = (chunk_end - chunk_start).total_seconds()
                daily_times[date] += duration
                daily_topics[date].add(topic)
    
    return daily_times, daily_topics

def calculate_streaks(daily_times):
    """Calculate study streaks."""
    if not daily_times:
        return 0, 0, []
    
    sorted_dates = sorted(daily_times.keys())
    
    # Calculate all streaks
    streaks = []
    current_streak = [sorted_dates[0]]
    
    for i in range(1, len(sorted_dates)):
        if (sorted_dates[i] - sorted_dates[i-1]).days == 1:
            current_streak.append(sorted_dates[i])
        else:
            if current_streak:
                streaks.append(current_streak)
            current_streak = [sorted_dates[i]]
    
    if current_streak:
        streaks.append(current_streak)
    
    # Find longest streak
    longest_streak = max(len(s) for s in streaks) if streaks else 0
    
    # Find current streak (if today or yesterday was studied)
    today = datetime.now().date()
    yesterday = today - timedelta(days=1)
    
    current_streak_length = 0
    if streaks and (today in streaks[-1] or yesterday in streaks[-1]):
        current_streak_length = len(streaks[-1])
    
    return longest_streak, current_streak_length, sorted_dates

def calculate_focus_score(daily_times, daily_topics, date):
    """Calculate focus score based on study patterns."""
    if date not in daily_times:
        return 0
    
    num_topics = len(daily_topics.get(date, set()))
    study_hours = daily_times[date] / 3600
    
    if study_hours == 0:
        return 0
    
    # Focus score: penalize for multiple topics
    # 100% for 1 topic, 75% for 2 topics, 50% for 3+ topics
    topic_factor = 1.0 if num_topics == 1 else (0.75 if num_topics == 2 else 0.5)
    
    # Bonus for longer study sessions
    duration_factor = min(1.0, study_hours / 4)  # Max out at 4 hours
    
    focus_score = topic_factor * duration_factor * 100
    return focus_score

def format_duration(seconds):
    """Format duration in seconds to human-readable string."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    
    if hours > 0:
        return f"{hours}h {minutes}m"
    else:
        return f"{minutes}m"

def main():
    # Connect to database
    conn = connect_db()
    
    # Get data
    sessions, pauses = get_study_data(conn)
    
    # Calculate daily study times with proper day attribution
    daily_times, daily_topics = calculate_daily_study_times(sessions, pauses)
    
    # Get dates for the last week
    today = datetime.now().date()
    last_week_start = today - timedelta(days=6)
    
    print("=" * 60)
    print("📚 STUDY STATISTICS REPORT")
    print("=" * 60)
    
    # Study time per day for the last week
    print("\n📅 LAST 7 DAYS STUDY TIME:")
    print("-" * 40)
    
    week_total = 0
    studied_days = 0
    
    for i in range(7):
        date = last_week_start + timedelta(days=i)
        study_seconds = daily_times.get(date, 0)
        week_total += study_seconds
        
        if study_seconds > 0:
            studied_days += 1
            topics = ', '.join(sorted(daily_topics.get(date, set())))
            print(f"{date.strftime('%a, %b %d')}: {format_duration(study_seconds):10} [{topics}]")
        else:
            print(f"{date.strftime('%a, %b %d')}: {'No study':10} ❌")
    
    # Calculate average
    avg_seconds = week_total / 7
    
    print("-" * 40)
    print(f"Week Total: {format_duration(week_total)}")
    print(f"Daily Average: {format_duration(avg_seconds)}")
    print(f"Days Studied: {studied_days}/7")
    
    # Streaks
    longest_streak, current_streak, all_dates = calculate_streaks(daily_times)
    
    print("\n🔥 STREAK INFORMATION:")
    print("-" * 40)
    print(f"Current Streak: {current_streak} days")
    print(f"Longest Streak: {longest_streak} days")
    
    # Missed days in the last week
    missed_days = []
    for i in range(7):
        date = last_week_start + timedelta(days=i)
        if date not in daily_times and date <= today:
            missed_days.append(date)
    
    if missed_days:
        print(f"\nMissed Days (last week): {', '.join(d.strftime('%b %d') for d in missed_days)}")
    else:
        print("\nMissed Days (last week): None! 🎉")
    
    # Today's performance
    print("\n📊 TODAY'S PERFORMANCE:")
    print("-" * 40)
    
    today_seconds = daily_times.get(today, 0)
    
    if today_seconds > 0:
        print(f"Study Time: {format_duration(today_seconds)}")
        
        # Compare to average
        if avg_seconds > 0:
            percentage = (today_seconds / avg_seconds) * 100
            if today_seconds > avg_seconds:
                diff = today_seconds - avg_seconds
                print(f"Performance: ✅ ABOVE average (+{format_duration(diff)}, {percentage:.0f}% of avg)")
            elif today_seconds < avg_seconds:
                diff = avg_seconds - today_seconds
                print(f"Performance: ⚠️ BELOW average (-{format_duration(diff)}, {percentage:.0f}% of avg)")
            else:
                print(f"Performance: ✓ EXACTLY average")
        
        # Focus score
        focus_score = calculate_focus_score(daily_times, daily_topics, today)
        focus_emoji = "🎯" if focus_score > 75 else ("👍" if focus_score > 50 else "💭")
        print(f"Focus Score: {focus_score:.0f}% {focus_emoji}")
        
        topics_today = daily_topics.get(today, set())
        print(f"Topics Studied: {', '.join(sorted(topics_today))}")
    else:
        print("No study time recorded today yet! 📝")
        if avg_seconds > 0:
            print(f"Daily average to beat: {format_duration(avg_seconds)}")
    
    # All-time stats
    print("\n📈 ALL-TIME STATISTICS:")
    print("-" * 40)
    
    total_days_studied = len(daily_times)
    total_study_seconds = sum(daily_times.values())
    
    print(f"Total Days Studied: {total_days_studied}")
    print(f"Total Study Time: {format_duration(total_study_seconds)}")
    
    if total_days_studied > 0:
        all_time_avg = total_study_seconds / total_days_studied
        print(f"All-Time Daily Average: {format_duration(all_time_avg)}")
    
    # Find best day
    if daily_times:
        best_day = max(daily_times.items(), key=lambda x: x[1])
        print(f"Best Study Day: {best_day[0].strftime('%b %d, %Y')} ({format_duration(best_day[1])})")
    
    # Debug info for multi-day sessions
    # print("\n🔍 DEBUG - Multi-day Session Breakdown:")
    # print("-" * 40)
    # for session in sessions:
    #     session_id, session_date, start_str, end_str, topic = session
    #     start_time = parse_datetime(start_str)
    #     end_time = parse_datetime(end_str) or datetime.now()
    #     
    #     if start_time.date() != end_time.date():
    #         print(f"Session {session_id} ({topic}): {start_time.date()} to {end_time.date()}")
    #         session_pauses = []
    #         for pause in pauses:
    #             if pause[1] == session_id:
    #                 pause_start = parse_datetime(pause[2])
    #                 pause_end = parse_datetime(pause[3])
    #                 session_pauses.append((pause_start, pause_end))
    #         
    #         # Show daily breakdown
    #         for date in sorted(daily_times.keys()):
    #             if date >= start_time.date() and date <= end_time.date():
    #                 if date in daily_times and topic in daily_topics.get(date, set()):
    #                     print(f"  → {date}: {format_duration(daily_times.get(date, 0))}")
    # 
    # print("\n" + "=" * 60)
    
    conn.close()

if __name__ == "__main__":
    main()
