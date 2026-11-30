"""Recognize requests for movement, scanning and capabilities in stationary mode."""
import re

from workstation_common.interaction import addressed_text


def stationary_request_kind(text):
    words = addressed_text(text)
    words = re.sub(r'^(?:please |bitte )?(?:(?:can|could|will|would) you |'
                   r'(?:kannst|könntest|würdest) du |(?:können|könnten|würden) sie )?'
                   r'(?:please |bitte )?', '', words)
    words = re.sub(r' (?:please|bitte)$', '', words)
    if re.fullmatch(r'(?:(?:(?:take|have|do) a )?look around(?: the room| here)?|scan (?:the room|your surroundings))'
                    r'(?: and (?:tell me|describe) what you see)?'
                    r'|(?:(?:schaue?|sieh|gucke?) (?:dich )?(?:(?:bitte|mal|einmal|hier) )*um'
                    r'|dich (?:(?:bitte|mal|einmal|hier) )*(?:umsehen|umschauen|umgucken))'
                    r'(?: und sag(?:e)? mir was du siehst)?', words):
        return 'scan'
    if re.fullmatch(r'what can you do(?: here)?|what are your capabilities|'
                    r'was kannst du(?: (?:hier|alles|tun|machen))*|welche fähigkeiten hast du', words):
        return 'capabilities'
    clauses = re.split(r' (?:and then|and|then|und dann|und|danach) ', words)
    motion = [
        bool(re.match(r'(?:drive|navigate|rotate|dance|wave|dock|undock|calibrate|stow|'
                      r'move(?:$| (?:forwards?|back|backwards?|closer|away|left|right|over|to|your|this|that|a little|\d+))|'
                      r'turn(?:$| (?:left|right|around|toward|towards|to|your|the robot|\d+))|'
                      r'follow(?:$| (?:me|us|him|her|that person|the person))|walk(?! (?:me|us) through\b)|'
                      r'go (?:there|to|forward|back|left|right)|(?:lead|guide|escort|accompany|take|bring) me (?:there|to|over|along)|'
                      r'come (?:here|to|closer)|pick (?:up|it up|this up)|grab|grasp|fetch|hand me|take (?:this|it) from|'
                      r'bring me (?:a|an|my|the|this|that)|(?:open|close) (?:the|that|this) door|'
                      r'(?:open|close|raise|extend|lift|lower) (?:your|the) (?:arm|gripper|hand)|'
                      r'(?:fahre?|gehe?)(?! ich\b| wir\b)|drehe?|folge?|tanze?|winke?|begleite?|'
                      r'komm (?:mit|her|zu)|bring[e]? (?:mir|mich)|greif[e]?|nimm|kalibrier[e]?|'
                      r'verstau[e]?|dock[e]?|(?:öffne|schließe|hebe|senke) (?:deinen|den) (?:greifer|arm))\b', clause)
             or re.fullmatch(r'(?:(?:mich|mir|dich|(?:den|deinen) (?:arm|greifer)|zur \w+|zum \w+)'
                             r'(?: \w+)* )?(?:begleiten|bringen|folgen|fahren|gehen|drehen|bewegen|'
                             r'heben|senken|öffnen|schließen|kalibrieren|zuwinken|winken|tanzen|andocken)', clause))
        for clause in clauses
    ]
    if any(motion):
        return 'motion' if all(motion) else 'mixed'
    return None
