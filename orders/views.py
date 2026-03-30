from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import CreateOrderRequestSerializer, OrderResponseSerializer
from .services import ValidationError, create_order


class OrderCreateView(APIView):
    def post(self, request, *args, **kwargs):
        request_serializer = CreateOrderRequestSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)

        try:
            order = create_order(
                user_id=request_serializer.validated_data["user_id"],
                goods=request_serializer.to_requested_goods(),
                promo_code_value=request_serializer.validated_data.get("promo_code"),
            )
        except ValidationError as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        response_serializer = OrderResponseSerializer(order)
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)