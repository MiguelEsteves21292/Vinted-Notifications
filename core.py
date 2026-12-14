import db
import cex
import requests
from pyVintedVN import Vinted, requester
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
from logger import get_logger

# Get logger for this module
logger = get_logger(__name__)


def process_query(query, name=None):
    """
    Process a Vinted query URL by:
    1. Checking if the URL is a brand URL and converting it to standard format if needed
    2. Parsing the URL and extracting query parameters
    3. Ensuring the order flag is set to "newest_first"
    4. Removing time and search_id parameters
    5. Rebuilding the query string and URL
    6. Checking if the query already exists in the database
    7. Adding the query to the database if it doesn't exist

    Args:
        query (str): The Vinted query URL
        name (str, optional): A name for the query. If provided, it will be used as the query name.

    Returns:
        tuple: (message, is_new_query)
            - message (str): Status message
            - is_new_query (bool): True if query was added, False if it already existed
    """
    # Check if the URL is a brand URL (format: url/brand/id-name)
    parsed_url = urlparse(query)
    path_parts = parsed_url.path.strip("/").split("/")

    if len(path_parts) >= 2 and path_parts[0] == "brand":
        # Extract the brand ID from the format "id-name"
        brand_id_with_name = path_parts[1]
        brand_id = brand_id_with_name.split("-")[0]

        # Create a new URL with the standard format
        new_path = "/catalog"
        new_query_params = {"brand_ids[]": [brand_id]}
        new_query_string = urlencode(new_query_params, doseq=True)

        # Rebuild the URL
        query = urlunparse(
            (parsed_url.scheme, parsed_url.netloc, new_path, "", new_query_string, "")
        )
        logger.info(f"Converted brand URL to standard format: {query}")

        # Parse the URL and extract the query parameters
        parsed_url = urlparse(query)

    query_params = parse_qs(parsed_url.query)

    # Ensure the order flag is set to newest_first
    query_params["order"] = ["newest_first"]
    # Remove time and search_id if provided
    query_params.pop("time", None)
    query_params.pop("search_id", None)
    query_params.pop("disabled_personalization", None)
    query_params.pop("page", None)

    # Rebuild the query string and the entire URL
    new_query = urlencode(query_params, doseq=True)
    processed_query = urlunparse(
        (
            parsed_url.scheme,
            parsed_url.netloc,
            parsed_url.path,
            parsed_url.params,
            new_query,
            parsed_url.fragment,
        )
    )

    # Some queries are made with filters only, so we need to check if the search_text is present
    if db.is_query_in_db(processed_query) is True:
        return "Query already exists.", False
    else:
        # add the query to the db
        db.add_query_to_db(processed_query, name)
        return "Query added.", True


def get_formatted_query_list():
    """
    Get a formatted list of all queries in the database.

    Returns:
        str: A formatted string with all queries, numbered
    """
    all_queries = db.get_queries()
    queries_keywords = []
    for query in all_queries:
        parsed_url = urlparse(query[1])
        query_params = parse_qs(parsed_url.query)

        # Get the name or Extract the value of 'search_text'
        query_name = (
            query[3]
            if query[3] is not None
            else query_params.get("search_text", [None])[0]
        )

        if query_name[0] is None:
            # Use query text instead of the whole query object
            queries_keywords.append([query[1]])
        else:
            queries_keywords.append(query_name)

    query_list = ("\n").join(
        [str(i + 1) + ". " + j for i, j in enumerate(queries_keywords)]
    )
    return query_list


def process_remove_query(number):
    """
    Process the removal of a query from the database.

    Args:
        number (str): The number of the query to remove or "all" to remove all queries

    Returns:
        tuple: (message, success)
            - message (str): Status message
            - success (bool): True if query was removed successfully
    """
    if number == "all":
        db.remove_all_queries_from_db()
        return "All queries removed.", True

    # Check if number is a valid digit
    if number.isdigit():
        # Remove the query from the database
        db.remove_query_from_db(number)
        return "Query removed.", True
    else:
        return "Invalid number.", False


def process_update_query(query_id, query, name):
    """
    Process the update of a query in the database.

    Args:
        query_id (int): The ID of the query to update
        query (str): The new Vinted query URL
        name (str, optional): A new name for the query. If provided, it will be used as the query name.

    Returns:
        tuple: (message, success)
            - message (str): Status message
            - success (bool): True if query was updated successfully
    """
    # Parse the URL and extract the query parameters
    parsed_url = urlparse(query)
    query_params = parse_qs(parsed_url.query)

    # Ensure the order flag is set to newest_first
    query_params["order"] = ["newest_first"]
    # Remove time and search_id if provided
    query_params.pop("time", None)
    query_params.pop("search_id", None)
    query_params.pop("disabled_personalization", None)
    query_params.pop("page", None)

    # Rebuild the query string and the entire URL
    new_query = urlencode(query_params, doseq=True)
    processed_query = urlunparse(
        (
            parsed_url.scheme,
            parsed_url.netloc,
            parsed_url.path,
            parsed_url.params,
            new_query,
            parsed_url.fragment,
        )
    )

    # Update the query in the database
    if db.update_query_in_db(query_id, processed_query, name):
        return "Query updated.", True
    else:
        return "Failed to update query.", False


def process_add_country(country):
    """
    Process the addition of a country to the allowlist.

    Args:
        country (str): The country code to add

    Returns:
        tuple: (message, country_list)
            - message (str): Status message
            - country_list (list): Current list of allowed countries
    """
    # Format the country code (remove spaces)
    country = country.replace(" ", "")
    country_list = db.get_allowlist()

    # Validate the country code (check if it's 2 characters long)
    if len(country) != 2:
        return "Invalid country code", country_list

    # Check if the country is already in the allowlist
    # If country_list is 0, it means the allowlist is empty
    if country_list != 0 and country.upper() in country_list:
        return f'Country "{country.upper()}" already in allowlist.', country_list

    # Add the country to the allowlist
    db.add_to_allowlist(country.upper())
    return "Country added.", db.get_allowlist()


def process_remove_country(country):
    """
    Process the removal of a country from the allowlist.

    Args:
        country (str): The country code to remove

    Returns:
        tuple: (message, country_list)
            - message (str): Status message
            - country_list (list): Current list of allowed countries
    """
    # Format the country code (remove spaces)
    country = country.replace(" ", "")

    # Validate the country code (check if it's 2 characters long)
    if len(country) != 2:
        return "Invalid country code", db.get_allowlist()

    # Remove the country from the allowlist
    db.remove_from_allowlist(country.upper())
    return "Country removed.", db.get_allowlist()


def get_user_country(profile_id):
    """
    Get the country code for a Vinted user.

    Makes an API request to retrieve the user's country code.
    Handles rate limiting by trying an alternative endpoint.

    Args:
        profile_id (str): The Vinted user's profile ID

    Returns:
        str: The user's country code (2-letter ISO code) or "XX" if it can't be determined
    """
    # Users are shared between all Vinted platforms, so we can use whatever locale we want
    url = f"https://www.vinted.fr/api/v2/users/{profile_id}?localize=false"
    response = requester.get(url)
    # That's a LOT of requests, so if we get a 429 we wait a bit before retrying once
    if response.status_code == 429:
        # In case of rate limit, we're switching the endpoint. This one is slower, but it doesn't RL as soon.
        # We're limiting the items per page to 1 to grab as little data as possible
        url = f"https://www.vinted.fr/api/v2/users/{profile_id}/items?page=1&per_page=1"
        response = requester.get(url)
        try:
            user_country = response.json()["items"][0]["user"]["country_iso_code"]
        except KeyError:
            logger.warning(
                "Couldn't get the country due to too many requests. Returning default value."
            )
            user_country = "XX"
    else:
        user_country = response.json()["user"]["country_iso_code"]
    return user_country


def process_items(queue):
    """
    Process all queries from the database, search for items, and put them in the queue.
    Uses the global items_queue by default, but can accept a custom queue for backward compatibility.

    Args:
        queue (Queue, optional): The queue to put the items in. Defaults to the global items_queue.

    Returns:
        None
    """

    # Check if scraper is paused
    if db.get_parameter("scraper_paused") == "True":
        return

    all_queries = db.get_queries()

    # Initialize Vinted
    vinted = Vinted()

    # Get the number of items per query from the database
    items_per_query = int(db.get_parameter("items_per_query"))

    # for each keyword we parse data
    for query in all_queries:
        all_items = vinted.items.search(query[1], nbr_items=items_per_query)
        # Filter to only include new items. This should reduce the amount of db calls.
        data = [item for item in all_items if item.is_new_item()]
        queue.put((data, query[0], query[1]))
        logger.info(f"Scraped {len(data)} items for query: {query[1]}")


def clear_item_queue(items_queue, new_items_queue):
    """
    Process items from the items_queue.
    This function is scheduled to run frequently.
    """
    if not items_queue.empty():
        data, query_id, query_url = items_queue.get()
        banwords_str = db.get_parameter("banwords")
        # Queries that skip CeX check and send notifications directly
        skip_cex = "catalog%5B%5D=3576" in query_url
        # Queries that use model name instead of title for CeX search
        use_model = "catalog%5B%5D=3661" in query_url
        is_phones = "catalog%5B%5D=3661" in query_url
        is_computers = "catalog%5B%5D=3580" in query_url
        is_tablets = "catalog%5B%5D=3728" in query_url
        for item in reversed(data):

            # If already in db, pass
            last_query_timestamp = db.get_last_timestamp(query_id)
            # The watermark is only meaningful when the API actually supplied a
            # listing time. Otherwise raw_timestamp is merely when we saw the item,
            # and comparing it against the watermark would discard new items.
            if (
                item.has_real_timestamp
                and last_query_timestamp is not None
                and last_query_timestamp >= item.raw_timestamp
            ):
                pass
            # In case of multiple queries, we need to check if the item is already in the db
            elif db.is_item_in_db_by_id(item.id) is True:
                # We update the timestamp
                db.update_last_timestamp(query_id, item.raw_timestamp)
                pass
            # If there's an allowlist and
            # If the user's country is not in the allowlist, we just update the timestamp
            elif db.get_allowlist() != 0 and (
                get_user_country(item.raw_data["user"]["id"])
            ) not in (db.get_allowlist() + ["XX"]):
                db.update_last_timestamp(query_id, item.raw_timestamp)
                pass
            # Check if the item title contains any banwords
            elif banwords_str and contains_banwords(item.title, banwords_str):
                # If it contains banwords, just update the timestamp and skip
                db.update_last_timestamp(query_id, item.raw_timestamp)
                pass
            else:
                # We create the message
                message_template = db.get_parameter("message_template")
                content = message_template.format(
                    title=item.title,
                    price=str(item.price) + " " + item.currency,
                    brand=item.brand_title,
                    image=None if item.photo is None else item.photo,
                )

                # Get item details (model + storage) for phones/computers/tablets
                details = None
                if is_phones or is_computers or is_tablets:
                    details = cex.get_vinted_item_details(item.url)

                # Check storage from page details or title
                storage = details["storage"] if details and details["storage"] else None
                title_lower = item.title.lower()
                has_512 = (
                    (storage and "512" in storage)
                    or "512" in title_lower
                )
                skip_by_storage = (
                    (is_phones and has_512)
                    or (is_computers and (has_512 or ("256" in (storage or "") or "256" in title_lower)))
                    or (is_tablets and (has_512 or ("256" in (storage or "") or "256" in title_lower)))
                )
                # Skip CeX for computers with high-end processors
                processor = details["processor"] if details and details["processor"] else None
                skip_by_processor = (
                    is_computers
                    and processor
                    and ("AMD Ryzen 7" in processor or "Intel Core i7" in processor)
                )

                if skip_cex or skip_by_storage or skip_by_processor:
                    # Send notification directly without CeX check
                    new_items_queue.put((content, item.url, "Open Vinted", None, None))
                else:
                    # Capacity (e.g. "64gb") from the listing parameters, shared by
                    # the phone/tablet exact-match branches.
                    capacity = ""
                    if storage:
                        digits = "".join(c for c in storage if c.isdigit())
                        if digits:
                            capacity = digits + "gb"
                    brand = item.brand_title or ""

                    # Determine the CeX match per category.
                    if is_phones or is_tablets:
                        # Phones/tablets: exact match by brand + model + capacity
                        # (+ grade). Never uses the description.
                        if details and details["model"]:
                            grade = "Libre B" if is_phones else "B"
                            match_term = f"{brand} {details['model']} {capacity} {grade}".strip()
                            cex_result = cex.match_cex_phone(match_term)
                        else:
                            # Model not found in the parameters: fall back to the
                            # title only (still no description).
                            match_term = item.title
                            cex_result = cex.match_cex_catalog(match_term) if match_term else None
                    else:
                        # Group A: the model is often only in the description, so
                        # always scrape it and search it too.
                        if details is None:
                            details = cex.get_vinted_item_details(item.url)
                        description = details.get("description") if details else None

                        candidates = []
                        if is_computers:
                            # Desktops/laptops: if a CPU is found (in title or
                            # description), match by extracted specs
                            # (CPU + RAM + storage) — authoritative, avoids the
                            # noisy description matching Windows/Office entries.
                            specs = cex.extract_pc_specs(f"{item.title} {description or ''}")
                            if specs and specs.startswith(("i3", "i5", "i7", "i9", "ryzen")):
                                candidates = [specs]
                        if not candidates:
                            # Smartwatches, cameras, lenses, VR, PC parts, and PCs
                            # without detectable specs: best of title, description
                            # alone, and title+description. The description often
                            # carries the model when the title doesn't; trying it
                            # alone lets it win without title noise diluting it,
                            # and best-of stops description noise from beating a
                            # good title match.
                            candidates = []
                            # Skip a title made of only generic words (e.g.
                            # "smartwatch"): it would match any "... Smartwatch"
                            # entry at score 100 and beat the real model match
                            # found in the description.
                            if not cex.is_generic_title(item.title):
                                candidates.append(item.title)
                            if description:
                                candidates.append(description)
                                candidates.append(f"{item.title} {description}")
                            if not candidates:
                                candidates = [item.title]

                        match_term = candidates[0]
                        cex_result = None
                        for term in candidates:
                            r = cex.match_cex_catalog(term)
                            if r and (cex_result is None or r["score"] > cex_result["score"]):
                                cex_result, match_term = r, term
                    vinted_price = float(item.price)

                    if cex_result:
                        # When CeX won't pay cash (cash_price == 0), estimate the
                        # cash value as the CeX sell price / 3.
                        cash_raw = cex_result["cash_price"]
                        if cash_raw > 0:
                            cex_cash_price = cash_raw
                            cash_src = "cash"
                        else:
                            cex_cash_price = cex_result["sell_price"] / 3
                            cash_src = "sell/3"
                        diff = vinted_price - cex_cash_price
                        print(f"------------------------------------------------------------")
                        print(f"[CeX] '{item.title}' (termo: '{match_term}')")
                        print(f"       match: '{cex_result['name']}' (score {cex_result['score']:.0f})")
                        print(f"       Vinted: {vinted_price}€ | CeX Cash ({cash_src}): {cex_cash_price:.2f}€ | Diff: {diff:.2f}€")
                        print(f"------------------------------------------------------------")
                        # Notify whenever CeX pays more than the Vinted price (any profit)
                        if diff < 0:
                            content += f"\n💰 CeX Cash: {cex_cash_price:.2f}€"
                            content += f"\n📊 Diferença: {diff:.2f}€"
                            new_items_queue.put((content, item.url, "Open Vinted", None, None))
                    else:
                        print(f"[CeX] '{item.title}' -> sem match no catalogo (termo: '{match_term}')")

                # Always add the item to the db to avoid reprocessing
                db.add_item_to_db(
                    id=item.id,
                    timestamp=item.raw_timestamp,
                    price=item.price,
                    title=item.title,
                    photo_url=item.photo,
                    query_id=query_id,
                    currency=item.currency,
                )


def contains_banwords(title, banwords_str):
    """
    Check if a title contains any banwords.

    Args:
        title (str): The title to check
        banwords_str (str): List of banwords separated by 3 pipe character
    Returns:
        bool: True if the title contains any banwords, False otherwise
    """

    # Split the banwords string into a list using pipe as delimiter
    banwords = [
        word.strip().lower() for word in banwords_str.split("|||") if word.strip()
    ]

    # If the list is empty, return False
    if not banwords:
        return False

    # Check if any banword is in the title (case-insensitive)
    title_lower = title.lower()
    for word in banwords:
        if word in title_lower:
            return True

    return False


def check_version():
    """
    Check if the application is up to date
    """
    try:
        # Get URL from the database
        github_url = db.get_parameter("github_url")
        # Get version from the database
        ver = db.get_parameter("version")
        # Get latest version from the repository
        url = f"{github_url}/releases/latest"
        response = requests.get(url)

        if response.status_code == 200:
            latest_version = response.url.split("/")[-1]
            is_up_to_date = ver == latest_version
            return is_up_to_date, ver, latest_version, github_url
        else:
            # If we can't check, assume it's up to date
            return True, ver, ver, github_url
    except Exception as e:
        logger.error(f"Error checking for new version: {str(e)}", exc_info=True)
        # If we can't check, assume it's up to date
        return True, ver, ver, github_url
