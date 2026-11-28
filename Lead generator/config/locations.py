"""
Countries, states (or emirates, cantons) and their main business cities, for the dashboard's
Find leads form. A city is searched as "City, State, Country" so the calling code and the
Google query are both clear.
"""

from typing import Dict, List

LOCATIONS: Dict[str, Dict[str, List[str]]] = {
    "India": {
        "Punjab": [
            "Amritsar", "Ludhiana", "Jalandhar", "Patiala", "Bathinda", "Mohali", "Pathankot", "Hoshiarpur",
            "Moga", "Phagwara", "Kapurthala", "Batala", "Firozpur", "Khanna", "Rajpura", "Zirakpur",
            "Sangrur", "Barnala", "Mandi Gobindgarh", "Muktsar", "Gurdaspur", "Tarn Taran", "Fazilka",
            "Nawanshahr", "Rupnagar",
        ],
        "Chandigarh": ["Chandigarh"],
        "Haryana": ["Gurugram", "Faridabad", "Panipat", "Ambala", "Karnal", "Sonipat", "Hisar", "Rohtak",
                    "Panchkula", "Yamunanagar", "Kurukshetra", "Sirsa"],
        "Delhi": ["Delhi", "Okhla", "Naraina", "Mayapuri", "Wazirpur", "Bawana", "Kirti Nagar", "Karol Bagh", "Chandni Chowk", "Lajpat Nagar", "Connaught Place", "Saket", "Rohini", "Dwarka", "Janakpuri", "Pitampura", "Mundka", "Narela", "Patparganj"],
        "Himachal Pradesh": ["Shimla", "Manali", "Dharamshala", "Solan", "Mandi", "Kullu", "Baddi"],
        "Jammu and Kashmir": ["Jammu", "Srinagar", "Katra"],
        "Uttarakhand": ["Dehradun", "Haridwar", "Rishikesh", "Haldwani", "Roorkee", "Nainital", "Rudrapur"],
        "Uttar Pradesh": ["Lucknow", "Noida", "Ghaziabad", "Kanpur", "Agra", "Varanasi", "Meerut", "Prayagraj",
                          "Bareilly", "Aligarh", "Moradabad", "Gorakhpur", "Mathura"],
        "Rajasthan": ["Jaipur", "Jodhpur", "Udaipur", "Kota", "Ajmer", "Bikaner", "Alwar", "Bhilwara", "Sikar",
                      "Jaisalmer"],
        "Gujarat": ["Ahmedabad", "Surat", "Vadodara", "Rajkot", "Gandhinagar", "Bhavnagar", "Jamnagar", "Morbi",
                    "Anand", "Vapi", "Junagadh"],
        "Maharashtra": ["Mumbai", "Pune", "Nagpur", "Nashik", "Thane", "Navi Mumbai", "Aurangabad", "Kolhapur",
                        "Solapur", "Amravati"],
        "Goa": ["Panaji", "Margao", "Mapusa", "Vasco da Gama"],
        "Madhya Pradesh": ["Indore", "Bhopal", "Jabalpur", "Gwalior", "Ujjain", "Sagar"],
        "Chhattisgarh": ["Raipur", "Bhilai", "Bilaspur"],
        "Karnataka": ["Bengaluru", "Mysuru", "Mangaluru", "Hubballi", "Belagavi", "Udupi"],
        "Kerala": ["Kochi", "Thiruvananthapuram", "Kozhikode", "Thrissur", "Kannur", "Kollam"],
        "Tamil Nadu": ["Chennai", "Coimbatore", "Madurai", "Tiruppur", "Salem", "Tiruchirappalli", "Erode", "Vellore"],
        "Telangana": ["Hyderabad", "Warangal", "Karimnagar"],
        "Andhra Pradesh": ["Visakhapatnam", "Vijayawada", "Guntur", "Tirupati", "Nellore"],
        "Odisha": ["Bhubaneswar", "Cuttack", "Rourkela", "Puri"],
        "West Bengal": ["Kolkata", "Siliguri", "Howrah", "Durgapur", "Asansol"],
        "Bihar": ["Patna", "Gaya", "Muzaffarpur", "Bhagalpur"],
        "Jharkhand": ["Ranchi", "Jamshedpur", "Dhanbad", "Bokaro"],
        "Assam": ["Guwahati", "Silchar", "Dibrugarh"],
        "Meghalaya": ["Shillong"],
        "Sikkim": ["Gangtok"],
        "Tripura": ["Agartala"],
        "Manipur": ["Imphal"],
        "Nagaland": ["Dimapur", "Kohima"],
        "Mizoram": ["Aizawl"],
        "Arunachal Pradesh": ["Itanagar"],
        "Puducherry": ["Puducherry"],
        "Ladakh": ["Leh"],
    },
    "United Arab Emirates": {
        "Dubai": ["Dubai"],
        "Abu Dhabi": ["Abu Dhabi", "Al Ain"],
        "Sharjah": ["Sharjah"],
        "Ajman": ["Ajman"],
        "Ras Al Khaimah": ["Ras Al Khaimah"],
        "Fujairah": ["Fujairah"],
        "Umm Al Quwain": ["Umm Al Quwain"],
    },
    "Switzerland": {
        "Zurich": ["Zurich", "Winterthur"],
        "Geneva": ["Geneva"],
        "Basel-Stadt": ["Basel"],
        "Bern": ["Bern"],
        "Vaud": ["Lausanne", "Montreux"],
        "Lucerne": ["Lucerne"],
        "Ticino": ["Lugano"],
        "St. Gallen": ["St. Gallen"],
        "Zug": ["Zug"],
    },
    "Australia": {
        "New South Wales": ["Sydney", "Newcastle", "Wollongong"],
        "Victoria": ["Melbourne", "Geelong"],
        "Queensland": ["Brisbane", "Gold Coast", "Cairns"],
        "Western Australia": ["Perth"],
        "South Australia": ["Adelaide"],
        "Australian Capital Territory": ["Canberra"],
        "Tasmania": ["Hobart"],
    },
}


def city_value(city: str, region: str, country: str) -> str:
    """The search string for a city, e.g. 'Amritsar, Punjab, India' or 'Dubai, United Arab Emirates'."""
    if city == region:
        return f"{city}, {country}"
    return f"{city}, {region}, {country}"


def options() -> Dict[str, Dict[str, List[Dict[str, str]]]]:
    """Countries -> regions -> [{name, value}] for the dashboard form."""
    return {
        country: {
            region: [{"name": c, "value": city_value(c, region, country)} for c in cities]
            for region, cities in regions.items()
        }
        for country, regions in LOCATIONS.items()
    }


def all_values() -> set:
    return {c["value"] for regions in options().values() for cities in regions.values() for c in cities}
