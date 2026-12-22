"""Manager class for handling apartment management operations."""

from datetime import datetime

from src.models import (
    Apartment,
    ApartmentEvent,
    ApartmentSettlement,
    Bill,
    Parameters,
    Tenant,
    TenantBlacklistEntry,
    TenantSettlement,
    Transfer,
)


class Manager:
    """Manager class responsible for loading data and providing methods
    to manage apartments, tenants, transfers, bills, and apartment events.
    """

    def __init__(self, parameters: Parameters):
        """Create a manager and load the data from JSON files.

        Args:
        ----
            parameters (Parameters): Paths to data files and transfer limits.

        Example:
        -------
            >>> from src.manager import Manager
            >>> from src.models import Parameters
            >>> manager = Manager(Parameters())

        """
        self.parameters = parameters
        """Configuration: paths to data files and transfer limits."""

        self.apartments = {}
        """Apartments by apartment key."""
        self.tenants = {}
        """Tenants by tenant key."""
        self.transfers = []
        """All transfers made by tenants, including deposits and refunds."""
        self.bills = []
        """All bills assigned to apartments."""
        self.tenants_blacklist = []
        """Blacklisted tenants with the reason."""
        self.apartment_events = []
        """Apartment events, empty until ``load_additional_data`` is called."""

        self.load_data()

    def load_data(self):
        """Load data from JSON files specified in the parameters.

        Called automatically by the constructor. Apartment events are not loaded here,
        use ``load_additional_data`` for them.

        Raises:
        ------
            FileNotFoundError: If any of the data files does not exist.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.load_data()

        """
        self.apartments = Apartment.from_json_file(self.parameters.apartments_json_path)
        self.tenants = Tenant.from_json_file(self.parameters.tenants_json_path)
        self.transfers = Transfer.from_json_file(self.parameters.transfers_json_path)
        self.bills = Bill.from_json_file(self.parameters.bills_json_path)
        self.tenants_blacklist = TenantBlacklistEntry.from_json_file(
            self.parameters.tenants_blacklist_json_path,
        )

    def load_additional_data(self):
        """Load additional data such as apartment events from JSON files.

        Must be called before ``generate_apartment_events_report``, because the constructor
        does not load the events.

        Raises:
        ------
            FileNotFoundError: If the events file does not exist.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.load_additional_data()

        """
        self.apartment_events = ApartmentEvent.from_json_file(
            self.parameters.apartment_events_json_path,
        )

    def generate_apartment_events_report(
        self,
        apartment_key: str,
        only_unsolved: bool = True,
    ) -> list[ApartmentEvent]:
        """Generate a report of apartment events for a given apartment key.

        Args:
        ----
            apartment_key (str): Key of the apartment, as used in ``apartments``.
            only_unsolved (bool): If True, solved events are skipped. Defaults to True.

        Returns:
        -------
            List[ApartmentEvent]: Events of the apartment that match the filter.

        Raises:
        ------
            ValueError: If the apartment key does not exist.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.load_additional_data()
            >>> manager.generate_apartment_events_report("apart-polanka")

        """
        if apartment_key not in self.apartments:
            raise ValueError("Apartment key does not exist")
        return [
            event
            for event in self.apartment_events
            if event.apartment == apartment_key
            and (not event.solved or not only_unsolved)
        ]

    def check_tenants_apartment_keys(self) -> bool:
        """Check if all tenants have valid apartment keys that exist in the apartments data.

        Returns:
        -------
            bool: True if every tenant is assigned to an existing apartment.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.check_tenants_apartment_keys()

        """
        for tenant in self.tenants.values():
            if tenant.apartment not in self.apartments:
                return False
        return True

    def get_apartment(self, apartment_key: str) -> Apartment | None:
        """Get an apartment by its key.

        Args:
        ----
            apartment_key (str): Key of the apartment, as used in ``apartments``.

        Returns:
        -------
            Apartment | None: The apartment, or None if the key does not exist.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.get_apartment("apart-polanka")

        """
        return self.apartments.get(apartment_key, None)

    def get_apartment_costs(
        self,
        apartment_key: str,
        year: int = None,
        month: int = None,
    ) -> float | None:
        """Calculate the total costs for a given apartment, optionally filtered by year/month.

        Args:
        ----
            apartment_key (str): Key of the apartment, as used in ``apartments``.
            year (int): Settlement year. If None, all years are included.
            month (int): Settlement month, from 1 to 12. If None, all months are included.

        Returns:
        -------
            float | None: Sum of the bills in PLN, or None if the apartment does not exist.

        Raises:
        ------
            ValueError: If the month is outside the range 1-12.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.get_apartment_costs("apart-polanka", year=2025, month=1)

        """
        if month is not None and (month < 1 or month > 12):
            raise ValueError("Month must be between 1 and 12")
        if apartment_key not in self.apartments:
            return None
        total_cost = 0.0
        for bill in self.bills:
            if (
                bill.apartment == apartment_key
                and (year is None or bill.settlement_year == year)
                and (month is None or bill.settlement_month == month)
            ):
                total_cost += bill.amount_pln
        return total_cost

    def get_settlement(
        self,
        apartment_key: str,
        year: int,
        month: int,
    ) -> ApartmentSettlement | None:
        """Get the apartment settlement for a given apartment key, year, and month.

        Args:
        ----
            apartment_key (str): Key of the apartment, as used in ``apartments``.
            year (int): Settlement year.
            month (int): Settlement month, from 1 to 12.

        Returns:
        -------
            ApartmentSettlement | None: The settlement, or None if the apartment does not exist.

        Raises:
        ------
            ValueError: If the month is outside the range 1-12.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.get_settlement("apart-polanka", year=2025, month=1)

        """
        if month < 1 or month > 12:
            raise ValueError("Month must be between 1 and 12")
        if apartment_key not in self.apartments:
            return None
        total_cost = self.get_apartment_costs(apartment_key, year, month)
        if total_cost is None:
            return None

        return ApartmentSettlement(
            key=f"{apartment_key}-{year}-{month}",
            apartment=apartment_key,
            year=year,
            month=month,
            total_due_pln=total_cost,
        )

    def create_tenants_settlements(
        self,
        apartment_settlement: ApartmentSettlement,
    ) -> list[TenantSettlement] | None:
        """Create tenant settlements based on the apartment settlement.

        The total cost is divided equally between all tenants of the apartment.

        Args:
        ----
            apartment_settlement (ApartmentSettlement): Settlement to divide between tenants.

        Returns:
        -------
            List[TenantSettlement] | None: One settlement per tenant, an empty list if the
                apartment has no tenants, or None if the apartment does not exist.

        Raises:
        ------
            ValueError: If the month is outside the range 1-12.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> settlement = manager.get_settlement("apart-polanka", year=2025, month=1)
            >>> manager.create_tenants_settlements(settlement)

        """
        if apartment_settlement.month < 1 or apartment_settlement.month > 12:
            raise ValueError("Month must be between 1 and 12")
        if apartment_settlement.apartment not in self.apartments:
            return None
        tenants_in_apartment = [
            tenant
            for tenant in self.tenants.values()
            if tenant.apartment == apartment_settlement.apartment
        ]
        if not tenants_in_apartment:
            return []

        return [
            TenantSettlement(
                tenant=tenant.name,
                apartment_settlement=apartment_settlement.key,
                month=apartment_settlement.month,
                year=apartment_settlement.year,
                total_due_pln=apartment_settlement.total_due_pln
                / len(tenants_in_apartment),
            )
            for tenant in tenants_in_apartment
        ]

    def get_debtors(self, apartment_key: str, year: int, month: int) -> list[str]:
        """Get a list of tenant names (debtors) for a given apartment key, year, and month.

        The apartment key must exist, a missing apartment is not handled by this method.

        Args:
        ----
            apartment_key (str): Key of the apartment, as used in ``apartments``.
            year (int): Settlement year.
            month (int): Settlement month, from 1 to 12.

        Returns:
        -------
            List[str]: Names of tenants who paid less than their share of the costs.

        Raises:
        ------
            ValueError: If the month is outside the range 1-12.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.get_debtors("apart-polanka", year=2025, month=1)

        """
        if month < 1 or month > 12:
            raise ValueError("Month must be between 1 and 12")
        output = []
        settlement = self.get_settlement(apartment_key, year, month)
        tenant_settlements = self.create_tenants_settlements(settlement)

        for tenant_settlement in tenant_settlements:
            tenant_transfers = [
                transfer
                for transfer in self.transfers
                if self.tenants[transfer.tenant].name == tenant_settlement.tenant
                and transfer.settlement_year == year
                and transfer.settlement_month == month
            ]
            total_paid = sum(
                transfer.amount_pln
                for transfer in tenant_transfers
                if transfer.settlement_year == year
                and transfer.settlement_month == month
            )
            if total_paid < tenant_settlement.total_due_pln:
                output.append(tenant_settlement.tenant)
        return output

    def calculate_tax(self, year: int, month: int, tax_rate: float) -> float:
        """Calculate the tax amount based on the total income from transfers.

        Args:
        ----
            year (int): Settlement year.
            month (int): Settlement month, from 1 to 12.
            tax_rate (float): Tax rate as a fraction, e.g. 0.085 for 8.5%.

        Returns:
        -------
            float: Tax amount in PLN, rounded to a whole number.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.calculate_tax(year=2025, month=1, tax_rate=0.085)

        """
        total_income = sum(
            transfer.amount_pln
            for transfer in self.transfers
            if transfer.settlement_year == year and transfer.settlement_month == month
        )
        return round(total_income * tax_rate, 0)

    def check_deposits(self) -> float:
        """Check if the total deposits from tenants cover the total due amounts.

        Returns:
        -------
            float: Paid deposits minus required deposits in PLN. A negative value means
                that some deposits are missing.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.check_deposits()

        """
        total_deposits = 0.0
        total_due = 0.0
        for _, tenant in self.tenants.items():
            total_deposits += sum(
                transfer.amount_pln
                for transfer in self.transfers
                if self.tenants[transfer.tenant].name == tenant.name
                and transfer.type == "deposit"
            )
            total_due += tenant.deposit_pln

        return total_deposits - total_due

    def get_annual_balance(self, year: int) -> float:
        """Calculate the annual balance for a given year based on transfers and bills.

        Args:
        ----
            year (int): The year for which to calculate the balance.

        Returns:
        -------
            float: The annual balance in PLN (transfers minus bills).

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.get_annual_balance(year=2025)

        """
        total_income = sum(
            transfer.amount_pln
            for transfer in self.transfers
            if transfer.settlement_year == year
        )
        total_due = sum(
            bill.amount_pln for bill in self.bills if bill.settlement_year == year
        )
        return total_income - total_due

    def has_any_bills(self, apartment_key: str, year: int, month: int) -> bool:
        """Check if there are any bills for a given apartment key, year, and month.

        Args:
        ----
            apartment_key (str): Key of the apartment, as used in ``apartments``.
            year (int): Settlement year.
            month (int): Settlement month, from 1 to 12.

        Returns:
        -------
            bool: True if at least one bill exists for the given period.

        Raises:
        ------
            ValueError: If the month is outside the range 1-12.
            ValueError: If the apartment key does not exist.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.has_any_bills("apart-polanka", year=2025, month=1)

        """
        if month < 1 or month > 12:
            raise ValueError("Month must be between 1 and 12")
        if apartment_key not in self.apartments:
            raise ValueError("Apartment key does not exist")
        return any(
            bill
            for bill in self.bills
            if bill.apartment == apartment_key
            and bill.settlement_year == year
            and bill.settlement_month == month
        )

    def check_transfers_amount_range(self) -> bool:
        """Check if all transfers have amounts within the specified range in parameters.

        Returns:
        -------
            bool: True if no transfer exceeds ``max_transfer_pln`` and no refund exceeds
                ``max_refund_pln``.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.check_transfers_amount_range()

        """
        for transfer in self.transfers:
            if (
                transfer.amount_pln > self.parameters.max_transfer_pln
                or transfer.amount_pln < -self.parameters.max_refund_pln
            ):
                return False
        return True

    def check_tenant_blacklist(self, tenant_name: str) -> bool:
        """Check if a tenant is in the blacklist.

        Args:
        ----
            tenant_name (str): Full name of the tenant to check.

        Returns:
        -------
            bool: True if the tenant is on the blacklist.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.check_tenant_blacklist("Jan Nowak")

        """
        return any(
            entry for entry in self.tenants_blacklist if entry.tenant == tenant_name
        )

    def check_transfers_tenant(self) -> bool:
        """Check if all transfers are associated with valid tenants and their agreement dates.

        Only the years of the agreement are compared, months are not checked.

        Returns:
        -------
            bool: True if all transfers are valid.

        Example:
        -------
            >>> manager = Manager(Parameters())
            >>> manager.check_transfers_tenant()

        """
        for transfer in self.transfers:
            if transfer.tenant not in self.tenants:
                return False
            if (
                transfer.settlement_year is not None
                and transfer.settlement_month is not None
            ):
                agreement_from = self.tenants[transfer.tenant].date_agreement_from
                agreement_from = datetime.strptime(agreement_from, "%Y-%m-%d").date()
                agreement_to = self.tenants[transfer.tenant].date_agreement_to
                agreement_to = datetime.strptime(agreement_to, "%Y-%m-%d").date()
                if (transfer.settlement_year < agreement_from.year) or (
                    transfer.settlement_year > agreement_to.year
                ):
                    return False

        return True
