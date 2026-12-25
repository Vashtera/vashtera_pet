"""Fictional listings for ``scripts.seed``. Streets and offers are made up."""

from dataclasses import dataclass

# Pixabay search phrases. Each phrase costs one API request per run.
FLATS = "apartment building"
LIVING = "living room interior"
BEDROOM = "bedroom interior"
KITCHEN = "kitchen interior"
HOUSE = "house exterior"
COTTAGE = "wooden cottage"
OFFICE = "office interior"
CAFE = "cafe interior"
SHOP = "store interior"
WAREHOUSE = "warehouse"


@dataclass(frozen=True)
class Listing:
    """One premise. City, street and house number identify it on a re-run.

    ``rooms`` is what the app shows: for homes, the bedrooms plus a living
    room (a studio has one room). ``photos`` holds one search phrase per
    photo; the first is the cover. ``price`` is in tenge per night.
    """

    city: str
    district: str
    street: str
    house_number: int
    premise_type: str
    rooms: int
    floor: int | None
    area: int
    price: int
    photos: tuple[str, ...]
    description: str


LISTINGS: tuple[Listing, ...] = (
    # Aktobe
    Listing(
        "Aktobe", "Center", "Saffron Street", 12, "apartments", 2, 4, 54, 16000,
        (LIVING, BEDROOM, KITCHEN),
        "Bright two-room flat with one bedroom and a separate living room. The "
        "kitchen has everything for home cooking, and shops are a short walk away.",
    ),
    Listing(
        "Aktobe", "North", "Falcon Lane", 7, "house", 4, 1, 135, 38000,
        (HOUSE, LIVING),
        "Family house with three bedrooms and a large living room. There is a "
        "fenced yard for children and parking for two cars.",
    ),
    Listing(
        "Aktobe", "Riverside", "Willow Bank", 3, "country_house", 3, 1, 90, 42000,
        (COTTAGE, BEDROOM),
        "Quiet country house by the river with two bedrooms and a lounge. Good for "
        "a weekend of fishing, barbecues and long evenings on the porch.",
    ),
    Listing(
        "Aktobe", "Center", "Merchant Square", 21, "commercial", 3, 2, 85, 30000,
        (OFFICE, OFFICE),
        "Three-room office on the second floor of a business building. It suits a "
        "small team, with a meeting room and fast internet included.",
    ),
    Listing(
        "Aktobe", "Industrial Zone", "Foundry Road", 40, "warehouse", 1, 1, 600, 65000,
        (WAREHOUSE, WAREHOUSE),
        "Dry single-hall warehouse with a level concrete floor. Trucks can drive up "
        "to the gate, and the yard is lit and guarded at night.",
    ),
    # Astana
    Listing(
        "Astana", "Left Bank", "Skyline Avenue", 18, "apartments", 3, 14, 92, 35000,
        (FLATS, LIVING, BEDROOM),
        "Modern three-room apartment on the 14th floor with two bedrooms and a wide "
        "living room. The windows look over the city lights.",
    ),
    Listing(
        "Astana", "Left Bank", "Glass Bridge Street", 5, "apartments", 1, 9, 36, 19000,
        (LIVING, KITCHEN),
        "Compact studio for one or two guests on a business trip. One open room "
        "holds the sleeping area, a desk and a small kitchen.",
    ),
    Listing(
        "Astana", "Old Town", "Birch Court", 11, "house", 5, 1, 190, 70000,
        (HOUSE, KITCHEN),
        "Spacious two-storey house with four bedrooms and a living room with high "
        "ceilings. Heated floors keep it comfortable in the coldest winter.",
    ),
    Listing(
        "Astana", "Left Bank", "Council Street", 30, "commercial", 6, 7, 210, 90000,
        (OFFICE, OFFICE),
        "Six-room office floor with a reception area and two meeting rooms. Ready "
        "for workshops, interviews or a project team that needs space.",
    ),
    Listing(
        "Astana", "Industrial Zone", "Cargo Street", 8, "warehouse", 2, 1, 1200, 140000,
        (WAREHOUSE, WAREHOUSE),
        "Large heated warehouse with a main hall and a separate sorting room. High "
        "racks and several loading gates speed up busy deliveries.",
    ),
    # Kostanay
    Listing(
        "Kostanay", "Center", "Linden Street", 26, "apartments", 2, 3, 50, 14000,
        (BEDROOM, KITCHEN, LIVING),
        "Cosy two-room flat on a green street with one bedroom and a sunny living "
        "room. Cafes and the central park are within ten minutes on foot.",
    ),
    Listing(
        "Kostanay", "West", "Orchard Street", 14, "apartments", 3, 5, 68, 18500,
        (FLATS, BEDROOM),
        "Three-room apartment for a family, with two bedrooms and a shared living "
        "room. The building has a quiet courtyard and a playground.",
    ),
    Listing(
        "Kostanay", "Pine Edge", "Forest Trail", 2, "country_house", 4, 1, 120, 48000,
        (COTTAGE, LIVING),
        "Country house at the edge of a pine forest, with three bedrooms and a warm "
        "living room. Come for skiing in winter and mushrooms in autumn.",
    ),
    Listing(
        "Kostanay", "Center", "Baker Street", 9, "commercial", 2, 1, 75, 28000,
        (CAFE, CAFE),
        "Ground-floor cafe space with a guest room and a separate kitchen. Good for "
        "a pop-up menu, a tasting evening or a private party.",
    ),
    Listing(
        "Kostanay", "Industrial Zone", "Granary Road", 33, "warehouse", 1, 1, 800, 60000,
        (WAREHOUSE, WAREHOUSE),
        "Single-hall storage building made for farm goods and packaged food. It is "
        "well ventilated and has a wide turning area for trailers.",
    ),
    # Almaty
    Listing(
        "Almaty", "Foothills", "Apple Blossom Street", 17, "apartments", 3, 6, 88, 40000,
        (LIVING, BEDROOM, KITCHEN),
        "Stylish three-room apartment near the foothills, with two bedrooms and an "
        "airy living room. The air is fresh and the city centre is close.",
    ),
    Listing(
        "Almaty", "Center", "Fountain Lane", 4, "apartments", 2, 2, 48, 27000,
        (FLATS, KITCHEN),
        "Renovated two-room flat in the old centre: one bedroom, one living room "
        "and a neat kitchen. Theatres and bookshops are around the corner.",
    ),
    Listing(
        "Almaty", "Foothills", "Canyon Road", 23, "country_house", 5, 1, 210, 110000,
        (COTTAGE, LIVING, BEDROOM),
        "Mountain retreat with four bedrooms and a living room for the whole group. "
        "Hiking paths start nearby, and the terrace is made for slow breakfasts.",
    ),
    Listing(
        "Almaty", "Center", "Gallery Street", 15, "commercial", 2, 1, 110, 75000,
        (SHOP, SHOP),
        "Street-level shop with a sales hall and a stock room. Large windows and "
        "steady foot traffic help a new brand get noticed.",
    ),
    Listing(
        "Almaty", "Industrial Zone", "Depot Street", 51, "warehouse", 3, 1, 950, 130000,
        (WAREHOUSE, WAREHOUSE),
        "City warehouse split into three storage rooms, handy for online shops. "
        "Couriers have their own entrance, and cameras cover every aisle.",
    ),
    # Aktau
    Listing(
        "Aktau", "Seaside", "Lighthouse Street", 6, "apartments", 2, 8, 58, 26000,
        (BEDROOM, LIVING, KITCHEN),
        "Two-room flat a short walk from the sea, with one bedroom and a light "
        "living room. Fall asleep to the breeze and swim before breakfast.",
    ),
    Listing(
        "Aktau", "Seaside", "Coral Street", 19, "apartments", 4, 5, 105, 44000,
        (FLATS, LIVING),
        "Four-room apartment for a big family holiday, with three bedrooms and a "
        "living room. The beach promenade is five minutes away.",
    ),
    Listing(
        "Aktau", "Dunes", "Sandstone Lane", 10, "house", 4, 1, 150, 60000,
        (HOUSE, BEDROOM, KITCHEN),
        "White stone house with three bedrooms and a cool, shaded living room. "
        "Guests get an outdoor shower and a place to store beach gear.",
    ),
    Listing(
        "Aktau", "Center", "Harbour Street", 27, "commercial", 2, 1, 95, 45000,
        (CAFE, CAFE),
        "Coffee bar near the port with a main room and a small back room. The "
        "counter and furniture are in place for a summer season.",
    ),
    Listing(
        "Aktau", "Port", "Anchor Road", 60, "warehouse", 2, 1, 1500, 160000,
        (WAREHOUSE, WAREHOUSE),
        "Port-side warehouse with two halls for containers and equipment. Customs "
        "paperwork can be handled in the neighbouring building.",
    ),
    # Atyrau
    Listing(
        "Atyrau", "East Bank", "Sturgeon Street", 13, "apartments", 2, 7, 60, 25000,
        (LIVING, KITCHEN, BEDROOM),
        "Comfortable two-room flat for long work trips: one bedroom and a living "
        "room with a desk. There is a laundry corner and a full-size fridge.",
    ),
    Listing(
        "Atyrau", "West Bank", "Bridge View", 22, "apartments", 3, 10, 84, 33000,
        (FLATS, BEDROOM),
        "Three-room apartment above the river with two bedrooms and a living room. "
        "Sunsets from the tenth floor are the best part of the day.",
    ),
    Listing(
        "Atyrau", "West Bank", "Reed Street", 16, "house", 3, 1, 110, 45000,
        (HOUSE, LIVING, BEDROOM),
        "One-storey house with two bedrooms and a friendly living room. The garden "
        "has a covered table for eight and an outdoor grill.",
    ),
    Listing(
        "Atyrau", "Center", "Engineer Street", 35, "commercial", 4, 3, 130, 58000,
        (OFFICE, OFFICE),
        "Four-room office for engineers and consultants. Two quiet rooms are "
        "perfect for calls, while the others fit up to twelve desks.",
    ),
    Listing(
        "Atyrau", "Industrial Zone", "Pipeline Road", 44, "warehouse", 1, 1, 1000, 120000,
        (WAREHOUSE, WAREHOUSE),
        "Single-hall warehouse for heavy spare parts and tools. The reinforced "
        "floor and an overhead crane make loading simple.",
    ),
    # Uralsk
    Listing(
        "Uralsk", "Old Town", "Bell Tower Street", 8, "apartments", 2, 2, 46, 13500,
        (BEDROOM, LIVING),
        "Charming two-room flat in the old town, with one bedroom and a small "
        "living room. Museums and historic streets begin at the doorstep.",
    ),
    Listing(
        "Uralsk", "North", "Maple Street", 31, "apartments", 1, 6, 33, 11000,
        (LIVING, KITCHEN),
        "Affordable studio for a student or a solo traveller. The single room has "
        "a sofa bed, a work table and a tidy kitchenette.",
    ),
    Listing(
        "Uralsk", "Riverside", "Ferry Lane", 5, "country_house", 3, 1, 95, 39000,
        (COTTAGE, BEDROOM, LIVING),
        "Wooden riverside cottage with two bedrooms and a living room. Borrow the "
        "bicycles, pick berries and enjoy the silence.",
    ),
    Listing(
        "Uralsk", "Center", "Tailor Street", 20, "commercial", 1, 1, 55, 22000,
        (SHOP, SHOP),
        "Small one-room shop for clothes, gifts or flowers. It is freshly painted "
        "and has a wide display window facing the street.",
    ),
    Listing(
        "Uralsk", "Industrial Zone", "Railway Street", 72, "warehouse", 2, 1, 700, 55000,
        (WAREHOUSE, WAREHOUSE),
        "Two-room warehouse next to the freight line, useful for furniture and "
        "building materials. Forklift rental is available on request.",
    ),
)
