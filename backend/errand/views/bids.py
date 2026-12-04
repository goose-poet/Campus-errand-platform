from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from errand.serializers.task import task_detail_data
from errand.services.bid_service import accept_bid, get_task, list_bids, submit_bid


@api_view(['GET', 'POST'])
def task_bids(request, task_id):
    if request.method in ('GET', 'HEAD'):
        return Response(list_bids(request.user, task_id))
    data = request.data
    if not isinstance(data, dict):
        raise ValidationError('Request body must be a JSON object.')
    result = submit_bid(request.user, task_id, data.get('eta_minutes'),
                        data.get('quoted_fee_cents'), data.get('message', ''))
    return Response(result, status=201)


@api_view(['POST'])
def bid_accept(request, bid_id):
    return Response(accept_bid(request.user, bid_id))


@api_view(['GET'])
def task_detail(request, task_id):
    return Response(task_detail_data(get_task(task_id), request.user))
