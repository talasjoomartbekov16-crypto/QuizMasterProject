from django.shortcuts import render

from .ranking import build_leaderboard

TOP_SIZE = 20


def rating(request):
    entries = build_leaderboard()
    top = entries[:TOP_SIZE]

    my = None
    if request.user.is_authenticated:
        my = next((e for e in entries if e['user_id'] == request.user.id), None)

    return render(request, 'attempts/rating.html', {
        'top': top,
        'my': my,
        'my_outside_top': bool(my) and my not in top,
        'players': len(entries),
    })