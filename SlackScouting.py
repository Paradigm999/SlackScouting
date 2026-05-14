import os
# import requests
from flask import Flask, request, jsonify
# import slack
from slackeventsapi import SlackEventAdapter
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from datetime import datetime
import statbotics
import tbapy
import json
import base64
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
from collections import Counter
# import numpy as np
# from shapely.geometry import LineString


app = Flask(__name__)

script_Dir = os.path.dirname(os.path.abspath(__file__))


# Load API keys from a separate file
with open(f"{script_Dir}/.config.json", 'r') as f:
    config = json.load(f)
    f.close()
SLACK_BOT_TOKEN = config['SLACK_BOT_TOKEN']
TBA_API_KEY = config["TBA_API_KEY"]
OUTPUT_CHANNEL_ID = config["OUTPUT_CHANNEL_ID"]
SIGNING_SECRET= config["SIGNING_SECRET"]
Listening_Channel_ID = config["Listening_Channel_ID"]

client = WebClient(token=SLACK_BOT_TOKEN)
slack_event_adapter = SlackEventAdapter(SIGNING_SECRET, '/slack/events', app)

tba = tbapy.TBA(TBA_API_KEY)

District = "2026fit"
District_Name = "FIRST In Texas"
Event_ID = "2026txcmp2"


# list to remember which event is used by each user or channel
Channel_Prefs = []
with open(f"{script_Dir}/.prefs.json", 'r') as f:
    Channel_Prefs = json.load(f)
    f.close()


Event_Name = ""
Last_Message_ID = ""

@ slack_event_adapter.on('message')
def message(payload):
    global Event_ID, Last_Message_ID
    
    event = payload.get('event', {})
    incoming_channel_id = event.get('channel')
    user_id = event.get('user')
    text = event.get('text').lower()

    if event.get('channel') != Listening_Channel_ID:
        output_channel = event.get('channel')
    else:
        output_channel = OUTPUT_CHANNEL_ID

    if user_id != "U0ASNC50P9A" and Last_Message_ID != event.get('client_msg_id'):  # prevent app from listening to itself and don't answer the same request twice
        print(payload)
        Last_Message_ID = event.get('client_msg_id')                # Messages were being processed twice
        args = text.split()                                         # Split into arguments based on spaces

        if args[0] == "help" or len(args) == 0:
            help(output_channel)
        
        if args[0] == "predict" or args[0] == "p":
            Predict_Outcome(text, output_channel)

        if args[0] == "team" or args[0] == "t":
            team(text, output_channel)

        if args[0] == "team_event_stats" or args[0] == "tes":
            team_event_stats(text, output_channel)

        if args[0] == "set_event":
            set_event_id(text, output_channel)

        if args[0] == "match_alliance_epa" or args[0] == "mae":
            match_alliance_epa(text, output_channel)
        
        if args[0] == "get_event":
            client.chat_postMessage(channel=output_channel,text=f"{Event_ID} - {Event_Name}")

        if args[0] == "pit":
            get_pit_scouting_data(text, output_channel)
        
        if args[0] == "test":
            test(text, output_channel)
        
        if args[0] == "savedata":
            savedata(text, output_channel)

        if args[0] == "scout" or args[0] == "s":
            get_match_scouting_data(text, output_channel)
		
        if args[0] == "scout_rank" or args[0] == "sr":
            get_match_scouting_data_rank_teams(text, output_channel)

        print("End of output\n\n")

def Output_Text_to_Slack(message, output_channel):
    # output text to a channel
    # txt = []
    # txt.append({"type": "section", "text": {"type": "mrkdwn", "text": f"{message}"}})
    if len(message) > 2900:
        client.chat_postMessage(channel=output_channel,text=message)
    else:
        client.chat_postMessage(channel=output_channel,blocks=[{"type": "section", "text": {"type": "mrkdwn", "text": f"{message}"}}],text=message)

def Output_Image_to_Slack(images, output_channel):
    # output image to a channel
    # images: {"file": image_filename, "comment": f"Picture from {eventname}"}
    if len(images) > 0:
        for image in images:
            try:
                response = client.files_upload_v2(
                    file=image["file"],
                    initial_comment=image["comment"],
                    channel=output_channel)
            except SlackApiError as e:
                # You will get a SlackApiError if "ok" is False
                assert e.response["ok"] is False
                # str like 'invalid_auth', 'channel_not_found'
                assert e.response["error"]
                print(f"Got an error: {e.response['error']}")

def Options(args, dint1=None, dint2=None, dtext1=None, dtext2=None, dtext3=None):
    # return options from the command line
    # returns int int str str
    int1 = int2 = None
    text1 = text2 = text3 = None
    Command = args.pop(0)
    for arg in args:
        if is_number(arg):
            if int1 == None:
                int1 = int(arg)
            else:
                int2 = int(arg)
        else:
            if text1 == None:
                text1 = arg
            elif text2 == None:
                text2 = arg
            else:
                text3 = arg
    # use the default values if given
    if int1 == None: int1 = dint1
    if int2 == None: int2 = dint2
    if text1 == None: text1 = dtext1
    if text2 == None: text2 = dtext2
    if text3 == None: text3 = dtext3

    return int1, int2, text1, text2, text3

def OptionsNew(args, opts):
    # return options from the command line
    # returns returned list
    # opts = [ [0, ["number"]], [1, [search list], default], [2, [search list], default], [3, ["AnyText"]] ]
    # Options can only contain one number and "AnyText" must be the last arguement
    returned = [None]*len(opts)
    Command = args.pop(0)
    for i in range(len(opts)):
        found = False
        for arg in args:
            for lookupvalue in opts[i][1]:
                # print(f"lookupvalue: {lookupvalue}")
                if lookupvalue == "number" and not found:
                    if is_number(arg):
                        returned[opts[i][0]] = int(arg)
                        found = True
                # if lookupvalue == "AnyText" and not found:
                #     returned[opts[i][0]] = int(arg)
                #     found = True
                if arg == lookupvalue and not found:
                    returned[opts[i][0]] = arg
                    found = True
        if not found:
            # arg not found in opts[i]
            # use the default if there is one
            if len(opts[i]) == 3:
                returned[opts[i][0]] = opts[i][2]
            else:
                # bad arguement given
                print(f"Bad arguement given: {arg}")
    # print(f"returned: {returned}")
    return returned

#######   TBA and Statbotics based functions
def Predict_Outcome(text, output_channel):
    sb = statbotics.Statbotics()
    
    message = get_string = matchtype = textreturn = ""
    matchnum = 0
    User_error = False
    
    args = text.split()  # Split into arguments based on spaces
    if len(args) < 2:
        message += f"Please provide a match number for the event {Event_ID} .\n ex: predict 2"
        User_error = True
    matchnum, NotUsed, matchtype, textreturn, notUsed = Options(args, None, None, "q", False, None)
    
    if not User_error:
        match matchtype:
            case "q" | "qual":
                get_string = f"{Event_ID}_qm{matchnum}"
                message += f"qualifier match {matchnum} "
            case "s" | "semi":
                get_string = f"{Event_ID}_sf{matchnum}m1"
                message += f"semi-final match {matchnum} "
            case "f" | "final":
                get_string = f"{Event_ID}_f1m{matchnum}"
                message += f"finals match {matchnum} "
        try:
            data = sb.get_match(get_string)["pred"]
            message = f"{data['winner'][0].upper() + data['winner'][1:]} is the projected winner in " + message + f"at {Event_Name}\n"
            message += f"Red win probability is {round(data['red_win_prob']*100)}%.  Blue win probability is {round(100-data['red_win_prob']*100)}%\n"
            message += f"Red expected score is {round(data['red_score'])}. Blue expected score is {round(data['blue_score'])}"
        except :
            print("That errored out")
            message =  f"{message} has not happened yet or did not happen at the event {Event_Name}."
    if textreturn:
        return message
    else:
        Output_Text_to_Slack(message, output_channel)

def team_event_stats(text, output_channel):
    message = ""
    User_error = False
    args = text.split()  # Split into arguments based on spaces
    if len(args) < 2:
        message += "Please provide a team number."
        User_error = True
    if not User_error:
        team = args[1]
        team_key = f"frc{team}"
        data = tba.event_matches(Event_ID)
        team_auto_scored = event_auto_scored = team_tele_scored = event_tele_scored = 0

        for x in data:
            event_auto_scored += (x["score_breakdown"]["blue"]["hubScore"]["autoPoints"]+x["score_breakdown"]["red"]["hubScore"]["autoPoints"])
            event_tele_scored += (x["score_breakdown"]["blue"]["hubScore"]["teleopPoints"]+x["score_breakdown"]["red"]["hubScore"]["teleopPoints"])
            if(team_key in x["alliances"]["red"]["team_keys"]):
                team_auto_scored += (x["score_breakdown"]["red"]["hubScore"]["autoPoints"])
                team_tele_scored += (x["score_breakdown"]["red"]["hubScore"]["teleopPoints"])
            elif (team_key in x["alliances"]["blue"]["team_keys"]):
                team_auto_scored += (x["score_breakdown"]["blue"]["hubScore"]["autoPoints"])
                team_tele_scored += (x["score_breakdown"]["blue"]["hubScore"]["teleopPoints"])
        event_auto_scored = round(event_auto_scored / len(data) / 2)
        event_tele_scored = round(event_tele_scored / len(data) / 2)
        team_auto_scored = round(team_auto_scored / len(data))
        team_tele_scored = round(team_tele_scored / len(data))
        message += f"{Event_Name}\n"
        message += f"Event mean auto points {event_auto_scored} \n"
        message += f"Event mean tele points {event_tele_scored} \n"
        message += f"{team} mean alliance auto points {team_auto_scored} \n"
        message += f"{team} mean alliance tele points {team_tele_scored} \n"
        message += f"{team}'s auto score is {'above' if event_auto_scored - team_auto_scored < 0 else 'below'} average by {abs(event_auto_scored - team_auto_scored)} \n"
        message += f"{team}'s tele score is {'above' if event_tele_scored - team_tele_scored < 0 else 'below'} average by {abs(event_tele_scored - team_tele_scored)} \n"

        Output_Text_to_Slack(message, output_channel)

def team(text, output_channel):
    message = ""
    year = 0
    User_error = False
    args = text.split()  # Split into arguments based on spaces
    if len(args) < 2:
        message += f"Please provide a team number to get their stats.\n ex: team 2848"
        User_error = True

    if not User_error:
        team = int(args[1])
        if len(args) > 2:
            year = args[2]
        else:
            year = datetime.now().year
        team_opr = team_dpr = team_ccwm = []
        # print(f"team: {team}  year: {year}")
        team_events = tba.team_events(team, year)
        
        for team_event in team_events:
            if "start_date" in team_event:
                if datetime.strptime(team_event["start_date"], "%Y-%m-%d") < datetime.now():                         # make sure the event has started
                    # print(f"start_date: {datetime.strptime(team_event["start_date"], "%Y-%m-%d")}  Now: {datetime.now()}")
                    if "key" in team_event:
                        eventid = team_event["key"]
                    
                    opr_data = tba.event_oprs(eventid)
                    # print(f"opr_data: {opr_data}")
                    team_opr.append(opr_data["oprs"][f"frc{team}"])
                    team_dpr.append(opr_data["dprs"][f"frc{team}"])
                    team_ccwm.append(opr_data["ccwms"][f"frc{team}"])

                    message += f"Stats for team {team} at {team_event['name']}:\nOPR:  {round(opr_data['oprs'][f'frc{team}'])}\n"
                    message += f"DPR:  {round(opr_data['dprs'][f'frc{team}'])}\n"
                    message += f"CCWM: {round(opr_data['ccwms'][f'frc{team}'])} \n"
        message += "OPR = Offensive Power Rating, DPR = Defensive Power Rating, CCWM = Calculated Contribution to Winning Margin\n"

        sb = statbotics.Statbotics()
        data = sb.get_team_year(int(team), datetime.now().year)
        # print(data)
        if "team" in data:
            message += f"\nTeam {data['team']} {data['name']}  AutoEPA: {data['epa']['breakdown']['auto_fuel']}  TeleEPA: {data['epa']['breakdown']['teleop_fuel']}  Total EPA: {data['epa']['breakdown']['total_points']}  Tx Rank: {data['epa']['ranks']['state']['rank']}  {data['record']['wins']}-{data['record']['losses']}-{data['record']['ties']}\n"
        
        Output_Text_to_Slack(message, output_channel)
        get_pit_scouting_data(f"pit {team} all", output_channel)
    
def test(text, output_channel):
    

    # return auto and teleop EPA for each team in a particulat match at the current or a specified event
    message = get_string = scouted = ""
    User_error = False
    args = text.split()  # Split into arguments based on spaces
    if len(args) < 2:
        message += f"Please provide a match number to get alliance stats.\n ex: match_alliance_opr qual 5"
        User_error = True
    opts = [[0, ["number"]], [1, ["q", "qual", "s", "semi", "f", "final"], "q"], [2, ["scouted"], False]]
    matchnum, matchtype, scouted = OptionsNew(args, opts)
    if not User_error:
        match matchtype:
            case "q" | "qual":
                get_string = f"{Event_ID}_qm{matchnum}"
                message += f"qualifier match {matchnum} "
            case "s" | "semi":
                get_string = f"{Event_ID}_sf{matchnum}m1"
                message += f"semi-final match {matchnum} "
            case "f" | "final":
                get_string = f"{Event_ID}_f1m{matchnum}"
                message += f"finals match {matchnum} "

        message +=  f"{Event_Name} {message} Alliance Breakdown:\n"
        
        # get the 6 teams
        data = tba.event_matches(Event_ID, simple=True)
        # print(f"Data: {data}")
        teams = []
        for match in data:
            if match['key'] == get_string:
                teams.append([match['alliances']['red']['team_keys'][0][3:], (255,0,0), "red", 0.75, 0.15])         # red
                teams.append([match['alliances']['red']['team_keys'][1][3:], (255,165,0), "red", 0.75, 0.25])       # orange
                teams.append([match['alliances']['red']['team_keys'][2][3:], (255,255,0), "red", 0.75, 0.35])       # yellow
                teams.append([match['alliances']['blue']['team_keys'][0][3:], (0,255,0), "blue", 0.15, 0.15])       # green
                teams.append([match['alliances']['blue']['team_keys'][1][3:], (0,0,255), "blue", 0.15, 0.25])       # blue
                teams.append([match['alliances']['blue']['team_keys'][2][3:], (0,255,255), "blue", 0.15, 0.35])     # cyan
        # print(teams)

        #Draw all 6 teams autos on the image
        with open(f"{script_Dir}/{Event_ID}-scouting.json", 'r') as f:
            data = json.load(f)
        f.close()
        
        match_count = 0
        image = Image.open(f"{script_Dir}/2026-field.png")
        image_width = image.width
        image_height = image.height
        draw = ImageDraw.Draw(image)
        auto_start = []
        for team in teams:
            # print(f"Team: {team[0]}  Color: {team[1]}")
            auto_lines = []
            for entry in data["entries"]:
                if "teamNumber" in entry:
                    if entry["teamNumber"] == int(team[0]):
                        match_count += 1
                        # draw on a picture
                        print(f"autoPath: {len(entry["gameData"]["auto"]["autoPath"])}")
                        for i in range(len(entry["gameData"]["auto"]["autoPath"])):
                            coord_array = []
                            if "position" in entry["gameData"]["auto"]["autoPath"][i]:
                                if team[2] == "red":
                                    coord_array.append([(1 - entry["gameData"]["auto"]["autoPath"][i]["position"]["x"]) * image_width, (1 - entry["gameData"]["auto"]["autoPath"][i]["position"]["y"]) * image_height])
                                else:
                                    coord_array.append([entry["gameData"]["auto"]["autoPath"][i]["position"]["x"] * image_width, entry["gameData"]["auto"]["autoPath"][i]["position"]["y"] * image_height])
                            if "pathPoints" in entry["gameData"]["auto"]["autoPath"][i]:
                                if "startPosition" in entry["gameData"]["auto"]:
                                    if entry["gameData"]["auto"]["startPosition"] != None:
                                        auto_start = entry["gameData"]["auto"]["startPosition"]
                                        # print(f"team: {team[0]} start: {auto_start}  pathPoints: {len(entry["gameData"]["auto"]["autoPath"][i]["pathPoints"])}")
                                        
                                        # if len(entry["gameData"]["auto"]["autoPath"][i]["pathPoints"]) >= 60:
                                        for h in entry["gameData"]["auto"]["autoPath"][i]["pathPoints"]:
                                            if team[2] == "red":
                                                coord_array.append([(1 - h["x"]) * image_width, (1 - h["y"]) * image_height])
                                            else:
                                                coord_array.append([h["x"] * image_width, h["y"] * image_height])
                                        # print(f"coord_array: {coord_array}")
                            if len(coord_array) > 0:
                                auto_lines.append([auto_start, coord_array])
            
                # combine autos based on start position
                # number of autos in each position determines line width
                # point clouds???
             
            for auto in auto_lines:
                for j in range(len(auto[1]) - 1):
                    draw.line([auto[1][j], auto[1][j+1]], fill=team[1], width=3)#+auto_run[1])
        
            # write team numbers on image with line colors
            font = ImageFont.truetype("DejaVuSans.ttf", 150)
            draw.text((team[3] * image_width, team[4] * image_height), team[0], font=font, fill=team[1])
            
        img_io = BytesIO()
        image.save(img_io, 'PNG')
        img_io.seek(0) # Reset buffer pointer to the beginning
        # img_b64 = base64.b64encode(img_io.getvalue()).decode('utf-8')
        try:
            response = client.files_upload_v2(
                file=img_io,
                initial_comment=f"All scouted auton paths for match {matchnum} at {Event_Name}",
                channel=output_channel)
        except SlackApiError as e:
            # You will get a SlackApiError if "ok" is False
            assert e.response["ok"] is False
            # str like 'invalid_auth', 'channel_not_found'
            assert e.response["error"]
            print(f"Got an error: {e.response['error']}")


    print(f"End")

def savedata(text, output_channel):
    
    args = text.split()  # Split into arguments based on spaces
    data = tba.event(args[1], simple=True)#, datetime.now().year)
    print(f"Data: {data}")
    with open(f"{script_Dir}/data.json", 'w') as file:
        json.dump(data, file)
    file.close()
    Output_Text_to_Slack(f"Data: {data}", output_channel)

def triangle(center):
    # return the coords for a triangle centered on center
    return [ [center, center + 5], [center - 4.33, center - 2.5], [center + 4.33, center - 2.5] ]

def match_alliance_epa(text, output_channel):
    # return auto and teleop EPA for each team in a particulat match at the current or a specified event
    message = get_string = scouted = ""
    User_error = False
    args = text.split()  # Split into arguments based on spaces
    if len(args) < 2:
        message += f"Please provide a match number to get alliance stats.\n ex: match_alliance_opr qual 5"
        User_error = True
    opts = [[0, ["number"]], [1, ["q", "qual", "s", "semi", "f", "final"], "q"], [2, ["scouted"], False]]
    matchnum, matchtype, scouted = OptionsNew(args, opts)
    if not User_error:
        match matchtype:
            case "q" | "qual":
                get_string = f"{Event_ID}_qm{matchnum}"
                message += f"qualifier match {matchnum} "
            case "s" | "semi":
                get_string = f"{Event_ID}_sf{matchnum}m1"
                message += f"semi-final match {matchnum} "
            case "f" | "final":
                get_string = f"{Event_ID}_f1m{matchnum}"
                message += f"finals match {matchnum} "

        message +=  f"{Event_Name} {message} Alliance Breakdown:\n"
        
        # get the 6 teams
        data = tba.event_matches(Event_ID, simple=True)
        # print(f"Data: {data}")
        teams = []
        for match in data:
            if match['key'] == get_string:
                teams.append(match['alliances']['red']['team_keys'][0][3:])   #data[matchnum]['alliances']['red']['team_keys'][0][3:])
                teams.append(match['alliances']['red']['team_keys'][1][3:])
                teams.append(match['alliances']['red']['team_keys'][2][3:])
                teams.append(match['alliances']['blue']['team_keys'][0][3:])
                teams.append(match['alliances']['blue']['team_keys'][1][3:])
                teams.append(match['alliances']['blue']['team_keys'][2][3:])
        print(teams)

        if scouted == "scouted":
            # show scouted data
            for i in range(6):
                if i == 0:
                    message += "RED\n"
                if i == 3 :
                    message += "Blue\n"
                message += f"{get_match_scouting_data(f"get_match_scouting_data {teams[i]} textreturn", output_channel)}\n"

        else:   # show statbotics data
            sb = statbotics.Statbotics()
            for i in range(6):
            # for team in teams:
                try:
                    data = sb.get_team_year(int(teams[i]), datetime.now().year)
                    # print(f"Data: {data}")
                    if i == 0:
                        message += "RED\n"
                    if i == 3 :
                        message += "Blue\n"
                    message += f"Team {data['team']} {data['name']}  AutoEPA: {data['epa']['breakdown']['auto_fuel']}  TeleEPA: {data['epa']['breakdown']['teleop_fuel']}   Total EPA: {data['epa']['breakdown']['total_points']}  Tx Rank: {data['epa']['ranks']['state']['rank']}  {data['record']['wins']}-{data['record']['losses']}-{data['record']['ties']}\n"
                    
                except :
                    print("Retrieving statbotics data failed.")
                    return f"{message} has not happened yet or did not happen at the event {Event_Name}."
            
        message += "\n"

        # Output_Text_to_Slack(message, output_channel)

        message += f"{Predict_Outcome(f"predict {matchtype} {matchnum} True", output_channel)}\n"
        
        message += "\n\n"
        for t in range(6):
            if t == 0:
                    message += "RED\n"
            if t == 3 :
                message += "Blue\n"
            message += f"{get_pit_scouting_data(f"pit {teams[t]} nopicture", output_channel)}\n"
        # print(f"message: {message}")
        Output_Text_to_Slack(message, output_channel)




##### Scouting data based functions
def get_pit_scouting_data(text, output_channel):
    # open the pit scouting json and get the data
    # show a team or list all scouted teams
    # nopicture causes a return
    message = ""
    nopicture = False
    list = False
    all = False
    team = 0
    images = []
    UserError = False
    BotError = False

    args = text.split()  # Split into arguments based on spaces
    for arg in args:
        if is_number(arg):
            team = int(arg)
        match arg:
            case "nopicture":
                nopicture = True
            case "list":
                list = True
            case "all":
                all = True

    if len(args) > 6:
        BotError = True

    if team == 0 and nopicture:
        message = "please specify a team number to see pit scouting with no picture.\n"
        UserError = True
    
    # default to only current event
    # show all only if pictures are allowed
    
    if nopicture:
        list = False
    if list:
        team = 0
        # nopicture = True

    # get all the pit scouting files
    # parse the eventIDs
    # open each file and parse the data
    files = [f for f in os.listdir(script_Dir) if os.path.isfile(os.path.join(script_Dir, f))]
    for file in files:
        if file.find("pitscouting.json") != -1 and not UserError:
            # found a pitscouting file
            eventid = file.split("-")[0]
            valid_eventID, eventname = verify_eventID(eventid)
            if valid_eventID:
                if eventid == Event_ID or all:                      # the file matches the current event ID or all was specified
                    if not list:
                        if nopicture: message += f"Pit data for {team}{f"at {eventid}" if all else ""}:  "
                        else: message += f"Pit scouting data for {team} at {eventname}:\n"
                    else: message += f"All pit scouted teams at {eventname}:\n"
                    # pit scouting file is named eventID-pitscouting.json
                    with open(f"{script_Dir}/{eventid}-pitscouting.json", 'r') as f:
                        data = json.load(f)
                    f.close()
                    txt = ""
                    img = []
                    txt, img = parse_pit_data(data, team, list, nopicture, eventname)
                    message += txt
                    images += img
                    data = ""
    # print(f"message: {message}")
    if not BotError:
        if not nopicture or list:
            # print(f"message: {message}")
            Output_Text_to_Slack(message, output_channel)
            if not list:
                if len(images) > 0 and not UserError:
                    Output_Image_to_Slack(images, output_channel)
        else:
            return message
    
def parse_pit_data(pitfile, team: int, list: bool, nopicture: bool, eventname):
    # parse the passed json
    message = ""
    images = []
    found_team = False
    last_message = ""
    teams = []

    if "entries" in pitfile:                                           # make sure the data is actually there
        for item in pitfile['entries']:
            if "teamNumber" in item:
                if not list and item['teamNumber'] == team and not found_team:
                    print(f"Found the team {item['teamNumber']}")   # found the corect team
                    found_team = True
                    scoutingmessage = ""
                    if "weight" in item:
                        scoutingmessage += f"weight: {item['weight']},  "
                    if "drivetrain" in item:
                        scoutingmessage += f"Drive: {item['drivetrain']},  "
                    if "canGoUnderTrench" in item['gameData']:
                        if item['gameData']['canGoUnderTrench'] != "false":
                            scoutingmessage += f"Trench: Yes,  "
                        else:
                            scoutingmessage += f"Trench: No,  "
                    else:
                        scoutingmessage += f"Trench: No,  "
                    if "notes" in item:
                        scoutingmessage += f"Notes: {item['notes']}"
                    # scoutingmessage += "\n"
                    # print(f"{eventname} scoutingmessage: {scoutingmessage}")
                    if scoutingmessage != last_message:             # only return the first pit scouted entry
                        message += scoutingmessage
                        last_message = scoutingmessage
                    
                        
                    # return the photo unless nopicture
                    if "robotPhoto" in item and not nopicture:
                        encoded_str = item['robotPhoto']
                        b64_string = encoded_str.split(",")[1]
                        image_bytes = base64.b64decode(b64_string)
                        # image_filename = f"{script_Dir}/images/{item['id']}.jpg"
                        # with open(image_filename, "wb") as fil:
                        #     fil.write(image_bytes)
                        # fil.close()
                        images.append({"file": image_bytes, "comment": f"Picture from {eventname}"})
                if list:
                    found_team = True
                    teams.append(item['teamNumber'])
                    # print(f"Team: {item['teamNumber']}")
    if list and len(teams) > 0:                                     # put the team lists into columns
        count = 1
        spaces = 15
        teams = sorted(teams)
        for i in range(0, len(teams), 4):
            message += f"{teams[i]}"
            for s in range(spaces - len(str(abs(teams[i])))):
                message += " "
            if i+1 < len(teams): 
                message += f"{teams[i+1]}"
                for s in range(spaces - len(str(abs(teams[i+1])))):
                    message += " "
            if i+2 < len(teams): 
                message += f"{teams[i+2]}"
                for s in range(spaces - len(str(abs(teams[i+2])))):
                    message += " "    
            if i+3 < len(teams): 
                message += f"{teams[i+3]}\n"
        message += "\n"
        # print(f"message: {message}")
    if not found_team:
        return f"Team {team} not found in pit scouting data from {eventname}.", []
    # print(f"{eventname} message: {message}")
    return message, images
    
def get_match_scouting_data(text, output_channel):
    # Get scouting data about a team
    message = textreturn = ""
    images = []
    User_error = False
    args = text.split()  # Split into arguments based on spaces
    if len(args) < 2:
        message += f"Please provide a team number to get scouted data.\n"
        User_error = True
    opts = [ [0, ["number"]], [1, ["textreturn"], False] ]
    team, textreturn = OptionsNew(args, opts)
    
    if not User_error:
        message = f"Match scouting data for {team}:  "
        with open(f"{script_Dir}/{Event_ID}-scouting.json", 'r') as f:
            data = json.load(f)
        f.close()

        no_show = 0
        auto_start = []                                 # 0=LTrench, 1=LBump, 2=Hub, 3=RBump, 4=RTrench
        auto_fuel = 0
        auto_trench_stuck = 0
        auto_bump_stuck = 0
        auto_broken_down = 0
        auto_outpost_collect_count = 0
        auto_depot_collect_count = 0
        auto_trench = False
        auto_bump = False
        teleop_fuel = 0
        teleop_passed = 0
        teleop_trench_stuck = 0                         # time in seconds
        teleop_bump_stuck = 0                           # time in seconds
        teleop_broken_down = 0
        teleop_playedDefense = 0
        teleop_defense_zones = ""
        teleop_defenseNotEffectiveCount = 0
        teleop_defenseSomewhatEffectiveCount = 0
        teleop_defenseVeryEffectiveCount = 0
        endgame_roles = []
        comments = ""
        match_num = 0
        colors = [(255,0,0), (255,255,0), (0,255,0), (0,0,255), (0,255,255)]
        colors_names = ["red", "yellow", "green", "blue", "cyan"]
        colors_pos = 0

        match_count = 0
        if not textreturn:
            image = Image.open(f"{script_Dir}/2026-field.png")
            image_width = image.width
            image_height = image.height
            draw = ImageDraw.Draw(image)
        for entry in data["entries"]:
            if "teamNumber" in entry:
                if entry["teamNumber"] == team:
                    match_count += 1
                    if "noShow" in entry:
                        no_show +=1
                    colors_pos = 0 #"noShow": true,
                    if "startPosition" in entry["gameData"]["auto"]:
                        if entry["gameData"]["auto"]["startPosition"] != None:
                            auto_start.append(entry["gameData"]["auto"]["startPosition"])
                            colors_pos = entry["gameData"]["auto"]["startPosition"]
                    if "fuelScoredCount" in entry["gameData"]["auto"]:
                        auto_fuel += entry["gameData"]["auto"]["fuelScoredCount"]
                    if "trenchStuckDuration" in entry["gameData"]["auto"]:
                        if entry["gameData"]["auto"]["trenchStuckDuration"] > 3000:
                            auto_trench_stuck += 1
                    if "bumpStuckDuration" in entry["gameData"]["auto"]:
                        if entry["gameData"]["auto"]["bumpStuckDuration"] > 3000:
                            auto_bump_stuck += 1
                    if "brokenDownDuration" in entry["gameData"]["auto"]:
                        if entry["gameData"]["auto"]["brokenDownDuration"] > 5000:
                            auto_broken_down += 1
                    if "outpostCollectCount" in entry["gameData"]["auto"]:
                        auto_outpost_collect_count += entry["gameData"]["auto"]["outpostCollectCount"]
                    if "depotCollectCount" in entry["gameData"]["auto"]:
                        auto_depot_collect_count += entry["gameData"]["auto"]["depotCollectCount"]
                    if "autoTrench" in entry["gameData"]["auto"]:
                        if entry["gameData"]["auto"]["autoTrench"] == True:
                            auto_trench = True
                    if "autoBump" in entry["gameData"]["auto"]:
                        if entry["gameData"]["auto"]["autoBump"] == True:
                            auto_bump = True
                    # teleop
                    if "fuelScoredCount" in entry["gameData"]["teleop"]:
                        teleop_fuel += entry["gameData"]["teleop"]["fuelScoredCount"]
                    if "fuelPassedCount" in entry["gameData"]["teleop"]:
                        teleop_passed += entry["gameData"]["teleop"]["fuelPassedCount"]
                    if "trenchStuckDuration" in entry["gameData"]["teleop"]:
                        if entry["gameData"]["teleop"]["trenchStuckDuration"] > 3000:
                            teleop_trench_stuck += 1
                    if "bumpStuckDuration" in entry["gameData"]["teleop"]:
                        if entry["gameData"]["teleop"]["bumpStuckDuration"] > 3000:
                            teleop_bump_stuck += 1
                    if "brokenDownDuration" in entry["gameData"]["teleop"]:
                        if entry["gameData"]["teleop"]["brokenDownDuration"] > 5000:
                            teleop_broken_down += 1
                    if "playedDefense" in entry["gameData"]["teleop"]:
                        teleop_playedDefense += entry["gameData"]["teleop"]["playedDefense"]
                    for z in entry["gameData"]["teleop"]["teleopPath"]:
                        if "type" in z:
                            if z["type"] == "defense":
                                if "zone" in z:
                                    teleop_defense_zones += f"{z["zone"]}, "
                    if "defenseNotEffectiveCount" in entry["gameData"]["teleop"]:
                        teleop_defenseNotEffectiveCount += entry["gameData"]["teleop"]["defenseNotEffectiveCount"]
                    if "defenseSomewhatEffectiveCount" in entry["gameData"]["teleop"]:
                        teleop_defenseSomewhatEffectiveCount += entry["gameData"]["teleop"]["defenseSomewhatEffectiveCount"]
                    if "defenseVeryEffectiveCount" in entry["gameData"]["teleop"]:
                        teleop_defenseVeryEffectiveCount += entry["gameData"]["teleop"]["defenseVeryEffectiveCount"]
                    if "matchNumber" in entry:
                        match_num = entry["matchNumber"]
                    if "comments" in entry:
                        if entry["comments"] != "":
                            comments += f"{entry["comments"]} in match {match_num}  "
                    if not textreturn and entry["gameData"]["auto"]["startPosition"] != None:
                        # draw on a picture
                        # image = Image.new("RGB", (400, 400), "white")
                        # draw = ImageDraw.Draw(image)
                        print(f"Color: {colors[colors_pos]}  color_pos: {colors_pos}")
                        for i in range(len(entry["gameData"]["auto"]["autoPath"])):
                            if "pathPoints" in entry["gameData"]["auto"]["autoPath"][i]:
                                # draw a path on the image
                                for j in range(len(entry["gameData"]["auto"]["autoPath"][i]["pathPoints"]) - 1):
                                    coord1x = entry["gameData"]["auto"]["autoPath"][i]["pathPoints"][j]["x"] * image_width
                                    coord1y = entry["gameData"]["auto"]["autoPath"][i]["pathPoints"][j]["y"] * image_height
                                    coord2x = entry["gameData"]["auto"]["autoPath"][i]["pathPoints"][j+1]["x"] * image_width
                                    coord2y = entry["gameData"]["auto"]["autoPath"][i]["pathPoints"][j+1]["y"] * image_height
                                    draw.line([(coord1x, coord1y), (coord2x, coord2y)], fill=colors[colors_pos], width=3)
        if not textreturn:
            img_io = BytesIO()
            image.save(img_io, 'PNG')
            img_io.seek(0) # Reset buffer pointer to the beginning
            images.append({"file": img_io, "comment": f"All scouted auton paths for team {team} at {Event_Name}"})

        # Auto Start point
        lt = lb = h = rb = rt = 0
        for m in auto_start:
            match m:
                case 0:
                    lt += 1
                case 1:
                    lb += 1
                case 2:
                    h += 1
                case 3:
                    rb += 1
                case 4:
                    rt += 1
        lt = lt / len(auto_start)
        lb = lb / len(auto_start)
        h = h / len(auto_start)
        rb = rb / len(auto_start)
        rt = rt / len(auto_start)


        # if not textreturn == "textreturn":
        #     message = f"Team {team} has been scouted in {match_count} matches.\n"
        #     message += f"Average fuel scored in Auto: {auto_fuel/match_count:.2f}.\n"
        #     message += f"Average fuel scored in teleop: {teleop_fuel/match_count:.2f}.\n"
        #     message += f"Auto:\n"
        #     message += f"Auto start: {f"Left trench: {round(lt*100)}%" if lt > 0 else ""}  {f"Left bumb: {round(lb*100)}%" if lb > 0 else ""}  {f"Hub: {round(h*100)}%" if h > 0 else ""}  {f"Right bump: {round(rb*100)}%" if rb > 0 else ""}  {f"Right trench: {round(rt*100)}%" if rt > 0 else ""}\n"
        #     message += f"{f"Bump has been used in Auto." if auto_bump else ""}  {f"Trench has been used in Auto." if auto_trench else ""}  {f"Times broken down in Auto: {auto_broken_down}." if auto_broken_down > 0 else ""} {f"No show count: {no_show}." if no_show > 0 else ""}\n"
        #     message += f"Times stuck on Bump in auto: {auto_bump_stuck}. Times stuck under trench in auto: {auto_trench_stuck}.\n"
        #     message += "Teleop:\n"
        #     message += f"Average fuel passed: {teleop_passed/match_count:.2f}  {f"Times broken down in Teleop: {teleop_broken_down}." if teleop_broken_down > 0 else ""}\n"
        #     message += f"Times played Defense: {teleop_playedDefense} in zones: {teleop_defense_zones}.  Defense was {f"bad {teleop_defenseNotEffectiveCount} times, " if teleop_defenseNotEffectiveCount > 0 else ""}{f"good {teleop_defenseSomewhatEffectiveCount} times, " if teleop_defenseSomewhatEffectiveCount > 0 else ""}{f"great {teleop_defenseVeryEffectiveCount} times." if teleop_defenseVeryEffectiveCount > 0 else ""}\n"
        #     message += f"{f"Scout comments: {comments}\n" if comments != "" else ""}"
        # else:
        # brief output
        message = f"Team {team} scouted in {match_count} matches.\n"
        message += f"Average fuel scored in Auto: {auto_fuel/match_count:.2f}.\n"
        message += f"Average fuel scored in teleop: {teleop_fuel/match_count:.2f}.\n"
        message += f"Auto start: {f"Left trench: {round(lt*100)}% ({colors_names[0]})" if lt > 0 else ""}  {f"Left bumb: {round(lb*100)}% ({colors_names[1]})" if lb > 0 else ""}  {f"Hub: {round(h*100)}% ({colors_names[2]})" if h > 0 else ""}  {f"Right bump: {round(rb*100)}% ({colors_names[3]})" if rb > 0 else ""}  {f"Right trench: {round(rt*100)}% ({colors_names[4]})" if rt > 0 else ""}\n"
        message += f"{f"Bump {f"and Trench " if auto_trench else ""}used in Auto." if auto_bump else ""} {f"Trench used in Auto." if auto_trench and not auto_bump else ""}  {f"broken in Auto: {auto_broken_down}." if auto_broken_down > 0 else ""} {f"No show count: {no_show}." if no_show > 0 else ""} Times stuck in auto: {auto_bump_stuck + auto_trench_stuck}.\n"
        message += f"Average fuel passed: {teleop_passed/match_count:.2f}  {f"broken in Teleop: {teleop_broken_down}." if teleop_broken_down > 0 else ""}\n"
        message += f"{f"Times played Defense: {teleop_playedDefense} Defense was {f"bad {teleop_defenseNotEffectiveCount} times, " if teleop_defenseNotEffectiveCount > 0 else ""}{f"good {teleop_defenseSomewhatEffectiveCount} times, " if teleop_defenseSomewhatEffectiveCount > 0 else ""}{f"great {teleop_defenseVeryEffectiveCount} times." if teleop_defenseVeryEffectiveCount > 0 else ""}" if teleop_playedDefense else ""}\n"            
    # print(f"textreturn: {textreturn}")
    if textreturn == "textreturn":
        return message
    else:
        Output_Text_to_Slack(message, output_channel)

        if len(images) > 0 and not User_error:
                Output_Image_to_Slack(images, output_channel)

def get_match_scouting_data_rank_teams(text, output_channel):
    # Get scouting data about a team
    args = text.split()  # Split into arguments based on spaces
    message = ""
    sort = "teleop_fuel"
    limit = 10
    for arg in args:
        if is_number(arg):
                limit = int(arg)
        match arg:
            case "team":
                sort = "teamnumber"
            case "auto":
                sort = "auto_fuel"
            case "teleop":
                sort = "teleop_fuel"

    with open(f"{script_Dir}/{Event_ID}-scouting.json", 'r') as f:
        data = json.load(f)
    f.close()
    match_count = 0
    teams = []
    teams.append({"teamnumber": 0, "auto_fuel": 0, "teleop_fuel": 0, "matches": 1})
    
    for entry in data["entries"]:
        teamnumber = auto_fuel = teleop_fuel = match_num = 0
        match_count += 1
        if "teamNumber" in entry: teamnumber = entry["teamNumber"]
        if "fuelScoredCount" in entry["gameData"]["auto"]: auto_fuel = entry["gameData"]["auto"]["fuelScoredCount"]
        # teleop
        if "fuelScoredCount" in entry["gameData"]["teleop"]: teleop_fuel = entry["gameData"]["teleop"]["fuelScoredCount"]
        if "matchNumber" in entry: match_num = entry["matchNumber"]
        found = False
        #if len(teams) > 0:
        for count in range(len(teams)):
            if teams[count]["teamnumber"] == teamnumber:
                # found the team in teams -- add the new record
                found = True
                teams[count] = ({"teamnumber": teamnumber, "auto_fuel": teams[count]["auto_fuel"] + auto_fuel, "teleop_fuel": teams[count]["teleop_fuel"] + teleop_fuel, "matches": teams[count]["matches"] + 1}) 
        if not found:
            teams.append({"teamnumber": teamnumber, "auto_fuel": auto_fuel, "teleop_fuel": teleop_fuel, "matches": 1})
    
            
    
    message += f"{match_count} matches processed\nDisplaying top {limit} results sorted by {sort}.\n"
    
    reversed = True
    if sort == "teamnumber":
        reversed = False
            
    count = 0
    for entry in sorted(teams, key=lambda x: x[sort], reverse=reversed):
        if entry["teamnumber"] > 0 and count <= limit:
            message += f"Team: {entry["teamnumber"]} Auto fuel: {round(entry["auto_fuel"] / entry["matches"])} Teleop fuel: {round(entry["teleop_fuel"] / entry["matches"])}\n"
            count += 1
    Output_Text_to_Slack(message, output_channel)




def set_event_id(text, output_channel):
    # set the global var Event_ID
    # Verify if the specified ID is valid, set the global var and then get the event name
    global Event_ID, Event_Name
    args = text.split()                                             # Split into arguments based on spaces
    message = ""
    User_Error = False
    if len(args) < 2:
        message += f"Please provide an Event ID.\n ex: set_event 2026txfar"
        User_Error = True
    
    if not User_Error:
        # verify that the new event ID is valid
        valid_eventID, eventname = verify_eventID(args[1])
        if valid_eventID:
            message += f"old EventID: {Event_ID}\n"
            message += f"Old event name: {Event_Name}\n"
            Event_ID = args[1]
            Event_Name = eventname
            message += f"New EventID: {Event_ID}\n"
            message += f"New event name: {Event_Name}"
        else:
            message = f"{args[1]} is not a valid event code in {District_Name} ({District})\n"
    
    Output_Text_to_Slack(message, output_channel)

def verify_eventID(eventID):
    # verify if an eventID is real
    # return bool, Event_name
    # verify that the new event ID is valid
    eventname = ""
    data = tba.event(eventID, simple=True)               # get events for the district
    found = False
    # for event in data:
    if "key" in data:                                          # verify that the "event_code" key exists
        if eventID == data["key"]:                             # verify that the event ID specified is present
            found = True
            if "name" in data:                                 # verify that the "name" key exists
                eventname = data["name"]
    return found, eventname

def is_number(s):
    try:
        float(s)
        return True
    except ValueError:
        return False
    
def help(output_channel):
    message =  "Usage:\n"
    message += "`help`  -  Gives you this helpful help message.\n"
    message += "Letters in parentesis `()` are shortcuts. i.e. `(p)redict` -> `p` or `predict`.\n"
    message += "Items in `[square brackets]` are optional.\n"
    message += "`(t)eam TEAM# [year]`  -  Gives the OPR, DPR and CCWM of any team at all events they have attended this year or in the specified year \n"
    message += "`(p)redict [(q)ual|(s)emi|(f)inal] MATCH#`  -  Predict the qual, semi, or final match specified. Defaults to `qual`\n"
    message += "`team_event_stats (tes) TEAM#` - Gives stats about a particular team at the current event.\n"
    message += "`match_alliance_epa (mea) [(q)ual|(s)emi|(f)inal] MATCH#`  -  Show auto and teleop EPA for all 6 teams in a given match.\n"
    message += "`pit TEAM#` -  Get pit scouting data for the specified team.\n"
    message += "\t\t`pit list`  -  List all teams that have been pit scouted.\n"
    message += "\t\t`all`  -  Show pit data from all scouted events\n"
    message += "\t\teg. `pit 8749 all`  -  This will show all pit data for all scouted events for team 8749\n"
    message += "\t\t`pit list all`  -  Show a list of all teams pit scouted at each event.\n"
    message += "`sr ('team', 'auto', teleop') (number to limit results)`  -  Scout Rankings - Show scouted teams by score. Specify a sort and a number or just a number"
    message += "\nUse `set_event 2026txfar` to look at match data for the Farmersville matches.\n"
    message += "\n"
    
    Output_Text_to_Slack(message, output_channel)



if __name__ == "__main__":
    valid_eventID, Event_Name = verify_eventID(Event_ID)
    if not valid_eventID:
        print(f"Invalid EVENT_ID specified in this script. Please correct and run again")
    else:
        app.run(port=3000,debug=True)



# eventID per channel??
# compare alliances in semi finals
# set_event current or reset


