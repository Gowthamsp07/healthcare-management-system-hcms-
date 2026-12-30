$(document).ready(function () {

    var table

    function reloadRows() {
        if (table) table.destroy();
        $('#datatable4 tbody').empty();
        getPrescribes();
    }

    function deletePrescribes(record) {
        swal({title:'Delete this prescription?', text:'The matching prescription record will be removed.', type:'warning', showCancelButton:true, confirmButtonText:'Delete'}, function (confirmed) {
            if (!confirmed) return;
            $.ajax({url:'prescribes/' + record.doc_id, method:'DELETE', contentType:'application/json', data:JSON.stringify({pat_id:record.pat_id,code:record.code,p_date:record.p_date})}).done(reloadRows);
        });
    }

    function updatePrescribes(data, id) {
        $.ajax({url:'prescribes/' + id, method:'PUT', contentType:'application/json', data:JSON.stringify(data)}).done(function () {
            $('.modal.in').modal('hide');
            reloadRows();
        });
    }

    function addPrescribes(data) {

        var settings = {
            "async": true,
            "crossDomain": true,
            "url": "prescribes",
            "method": "POST",
            "headers": {
                "content-type": "application/json",
                "cache-control": "no-cache",
                "postman-token": "2612534b-9ccd-ab7e-1f73-659029967199"
            },
            "processData": false,
            "data": JSON.stringify(data)
        }

        $.ajax(settings).done(function (response) {
            $('.modal.in').modal('hide')
            $.notify("Prescribes Added Successfully", {"status":"success"});
            table.destroy();
            $('#datatable4 tbody').empty(); // empty in case the columns change
            getPrescribes()
        });

    }

    function getPrescribes() {

        var settings = {
            "async": true,
            "crossDomain": true,
            "url": "prescribes",
            "method": "GET",
            "headers": {
                "cache-control": "no-cache"
            }
        }

        $.ajax(settings).done(function (response) {



            table = $('#datatable4').DataTable({
                "bDestroy": true,
                'paging': true, // Table pagination
                'ordering': true, // Column ordering
                'info': true, // Bottom left status text
                aaData: response,
                "aaSorting": [],
                aoColumns: [
                {
                    mData: 'doc_id'
                },
                {
                    mData: 'doc_first_name'
                },
                {
                    mData: 'doc_last_name'
                },
                {
                    mData: 'pat_id'
                },
                {
                    mData: 'pat_first_name'
                },
                {
                    mData: 'pat_last_name'
                },
                {
                    mData: 'code'
                },
                {
                    mData: 'p_date'
                },
                {
                    mData: 'app_id'
                },
                {
                    mData: 'dose'
                }
                ]
            });
            $('#datatable4 tbody').on('click', '.delete-btn', function () {
                var data = table.row($(this).parents('tr')).data();
                deletePrescribes(data)

            });
            $('.btn-edit').one("click", function(e) {
                var data = table.row($(this).parents('tr')).data();
                $('#myModal').modal().one('shown.bs.modal', function (e) {
                    for (var key in data) {
                        $("[name=" + key + "]").val(data[key])
                    }
                    $("#savetheprescribes").off("click").on("click", function(e) {
                        var instance = $('#detailform').parsley();
                        instance.validate()
                        if(instance.isValid()){
                            jsondata = $('#detailform').serializeJSON();
                            updatePrescribes(jsondata, data.doc_id)
                        }

                    })
                })



            });

        });


    }




    $("#addPrescribes").click(function () {
        $('#detailform input,textarea').val("")
        $('#myModal').modal().one('shown.bs.modal', function (e) {

            $(".form_datetime").datetimepicker({
             format: 'yyyy-mm-dd hh:ii:ss',
             startDate:new Date(),
             initialDate: new Date()
            });
            $("#savetheprescribes").off("click").on("click", function(e) {
                var instance = $('#detailform').parsley();
                instance.validate()
                if(instance.isValid()){
                    jsondata = $('#detailform').serializeJSON();
                    addPrescribes(jsondata)
                }

            })

        })

    })


    getPrescribes()
})



