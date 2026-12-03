from rest_framework.decorators import api_view
from rest_framework.response import Response

from errand.selectors.task import board_page, my_tasks
from errand.serializers.task import BoardQuery, CancelInput, CreateInput, MineQuery, StatusInput
from errand.services.order_service import advance_status, cancel_task, create_task


@api_view(['GET', 'HEAD', 'POST'])
def task_collection(request):
    if request.method in ('GET', 'HEAD'):
        form = BoardQuery(data=request.query_params)
        form.is_valid(raise_exception=True)
        return Response(board_page(form.validated_data, viewer=request.user))

    form = CreateInput(data=request.data)
    form.is_valid(raise_exception=True)
    return Response(create_task(request.user, form.validated_data), status=201)


@api_view(['POST'])
def task_cancel(request, task_id):
    form = CancelInput(data=request.data)
    form.is_valid(raise_exception=True)
    return Response(cancel_task(request.user, task_id, form.validated_data['reason']))


@api_view(['GET', 'HEAD'])
def task_mine(request):
    form = MineQuery(data=request.query_params)
    form.is_valid(raise_exception=True)
    query = form.validated_data
    return Response(my_tasks(request.user, role=query['role'], statuses=query.get('status'),
                             page=query['page'], page_size=query['page_size']))


@api_view(['POST'])
def task_status(request, task_id):
    form = StatusInput(data=request.data)
    form.is_valid(raise_exception=True)
    return Response(advance_status(request.user, task_id, **form.validated_data))
